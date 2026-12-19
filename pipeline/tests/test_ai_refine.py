"""AI 2차 가공 — 새 글은 AI 가 쓴 뒤에만 공개되고, 피클 경로와 MCP 경로가 같은 함수를 탄다."""

from __future__ import annotations

import datetime as dt
import inspect
import unittest
from pathlib import Path

from edu_data import ai_refine, cli, pipeline, source

TODAY = dt.date(2026, 12, 7)
SRC = Path(__file__).resolve().parents[1] / "src" / "edu_data"


def _row(program_id: str = "cbe_welfare:1", *, status: str = "pending", guide: dict | None = None) -> dict:
    return {
        "id": program_id,
        "slug": "cbe-welfare-1",
        "status": status,
        "name": "2026년 맞춤형복지 운영계획",
        "content_hash": "h1",
        "attachment_hash": "a1",
        "attachment_text": "가" * 800,
        "guide": guide
        if guide is not None
        else {
            "headline": "규칙 초안",
            "quick": {"who": "교원", "when": "12월 15일까지"},
            "forms": [{"name": "붙임1.hwp", "url": "https://example.go.kr/a.hwp"}],
            "quality": {"ok": True, "attachment_chars": 800},
        },
    }


def _receipts(program_id: str, text: str) -> list[str]:
    return [part["receipt"] for part in source.parts(program_id, text)]


def _item(program_id: str = "cbe_welfare:1", *, text: str = "가" * 800, **guide) -> dict:
    """AI 가 쓴 항목 — 원문 조각을 끝까지 읽고 받은 확인표(receipts)를 단다."""
    written = {"headline": "교원 맞춤형복지 점수는 12월 15일까지 청구해요", "quick": {"who": "교원", "when": "12월 15일까지"}}
    written.update(guide)
    return {"id": program_id, "content_hash": "h1", "receipts": _receipts(program_id, text), "guide": written}


def _long(n: int, mark: str = "가") -> str:
    """문단이 있는 긴 원문 n자."""
    paragraph = mark * 499 + "\n"
    return (paragraph * (n // 500 + 1))[:n]


class FakeDb:
    def __init__(self, rows: list[dict]):
        self.rows = {row["id"]: row for row in rows}
        self.applied: list[dict] = []
        self.upserts: list[dict] = []

    def program_states(self, ids=None):
        return [
            {
                "id": row["id"],
                "status": row["status"],
                # 2026-12-15: 구판 판정은 제목 연도 + 소스로 한다
                "name": row.get("name"),
                "source": row.get("source"),
                "views": row.get("views", 0),
                "apply_end": row.get("apply_end"),
                "posted_at": row.get("posted_at"),
                "content_hash": row.get("content_hash"),
                "attachment_hash": row.get("attachment_hash"),
                "attachments": row.get("attachments") or [],
                "attachment_meta": row.get("attachment_meta") or [],
                "refined_by": (row.get("guide") or {}).get("refined_by"),
                "ai_content_hash": (row.get("guide") or {}).get("content_hash"),
                "ai_attachment_hash": (row.get("guide") or {}).get("attachment_hash"),
            }
            for row in self.rows.values()
            if ids is None or row["id"] in ids
        ]

    def programs_by_ids(self, ids):
        return [dict(self.rows[i]) for i in ids if i in self.rows]

    def refine_rules(self):
        return {"version": "7", "body": "교직원 말로 쓴다"}

    def upsert_program(self, payload):
        self.upserts.append(payload)
        row = self.rows.setdefault(payload["id"], {"id": payload["id"], "status": "published"})
        if payload.get("status"):
            row["status"] = payload["status"]
        row["content_hash"] = payload.get("content_hash") or row.get("content_hash")
        return "updated"

    def apply_refined(self, payload):
        row = self.rows.get(payload["id"])
        if row is None:
            return "missing"
        if payload.get("content_hash") != row.get("content_hash"):
            return "stale"
        row["guide"] = payload["guide"]
        self.applied.append(payload)
        return "applied"

    def patch_program(self, program_id, fields, *, content_hash):
        row = self.rows.get(program_id)
        if row is None or row.get("content_hash") != content_hash:
            return False
        row.update(fields)
        return True


class QueueTest(unittest.TestCase):
    def test_order_is_new_then_changed_then_upgrade(self):
        ai = {"refined_by": "ai", "content_hash": "h1", "attachment_hash": "a1"}
        db = FakeDb([
            _row("s:upgrade", status="published"),
            _row("s:done", status="published", guide=ai),
            _row("s:changed", status="published", guide={**ai, "content_hash": "old"}),
            _row("s:new"),
            {**_row("s:closed"), "apply_end": "2026-12-01"},
            _row("s:retired", status="retired"),
        ])
        payload = ai_refine.queue(db, limit=10, today=TODAY)
        self.assertEqual([(i["id"], i["reason"]) for i in payload["items"]],
                         [("s:new", "new"), ("s:changed", "changed"), ("s:upgrade", "upgrade")])
        self.assertEqual(payload["rules"], {"version": "7", "text": "교직원 말로 쓴다"})
        self.assertIn("content_hash", payload["spec"])
        self.assertNotIn("quality", payload["items"][0]["draft"])

    def test_empty_attachment_is_not_queued(self):
        """첨부를 못 읽은 글은 AI 가 쓸 재료가 없다 — 대기열 두 칸을 비우지 않는다 (2026-12-08).

        goegn_help:1413770·1413768 은 attachment_text 가 0자여서 AI 가 쓴 글도 공개 검사를 못 넘었다.
        """
        db = FakeDb([
            {**_row("s:empty"), "attachment_text": ""},
            {**_row("s:tiny"), "attachment_text": "짧은 안내"},
            _row("s:real"),
        ])
        payload = ai_refine.queue(db, limit=5, today=TODAY)
        self.assertEqual([item["id"] for item in payload["items"]], ["s:real"])
        self.assertEqual(payload["counts"]["short"], 2)
        self.assertEqual(payload["counts"]["exported"], 1)

    def test_short_attachment_skips_do_not_use_up_limit(self):
        """빈 첨부 글이 앞 순서를 차지해도 그 뒤 글로 limit 을 채운다."""
        db = FakeDb([
            {**_row("s:a-empty"), "attachment_text": ""},
            {**_row("s:b-empty"), "attachment_text": "\x00"},
            _row("s:c-real"),
            _row("s:d-real"),
        ])
        payload = ai_refine.queue(db, limit=2, today=TODAY)
        self.assertEqual([item["id"] for item in payload["items"]], ["s:c-real", "s:d-real"])


    def test_body_only_notice_is_queued_with_board_body(self):
        """첨부 없이 게시판 본문만 있는 공고도 대기열에 오르고, 본문 확인표로 반영·공개된다(2026-12-13).

        예전에는 첨부 50자 미만이라 늘 빠져, 본문형 공고(시간강사·기간제 채용)가 pending 에 머물렀다.
        """
        body = "남문초등학교 시간강사 채용 공고입니다. 접수 기간은 12월 15일부터 12월 19일까지이며 방문 또는 전자우편으로 접수합니다. " * 3
        row = {
            **_row("s:body"),
            "attachment_text": "",
            "attachment_meta": [{"name": "없음.hwp", "chars": 0, "warning": "못 읽음"}],
            "extra": {"body_text": body},
            "guide": {"headline": "규칙 초안", "quick": {"who": "교원"}, "quality": {"ok": False, "attachment_chars": 0}},
        }
        db = FakeDb([row, {**_row("s:none"), "attachment_text": "", "extra": {"body_text": "붙임 참고"}}])
        payload = ai_refine.queue(db, limit=5, today=TODAY)
        self.assertEqual([item["id"] for item in payload["items"]], ["s:body"])
        self.assertEqual(payload["counts"]["short"], 1)
        item = payload["items"][0]
        self.assertEqual("".join(part["text"] for part in item["source_parts"]), body)
        self.assertEqual(item["source"]["files"], [])
        self.assertEqual(ai_refine.source_part(db, "s:body", 1)["receipt"], item["source_parts"][0]["receipt"])
        written = _item("s:body", text=body)
        self.assertIsNone(ai_refine.receipt_problem(written, db.rows["s:body"]))
        guide, problems = ai_refine.build_guide(written, db.rows["s:body"])
        self.assertGreaterEqual(guide["quality"]["body_chars"], 100)
        self.assertEqual(ai_refine.apply(db, {"items": [written]})["published"], ["s:body"])

    def test_form_only_attachment_uses_board_body_too(self):
        """첨부가 서식(응시원서 양식)뿐이면 게시판 본문을 **함께** 원문으로 쓴다 (2026-12-16).

        pen_job:1186537 은 첨부가 「응시원서 양식」(1,973자) 하나라 첨부만 원문이 됐고,
        게시판 본문(접수 기간·강사료·접수처)을 잃었다. 사람이 DB 로 본문을 다시 메워야 했다.
        """
        body = "남문초등학교 기간제 강사 채용 공고입니다. 접수 기간은 12월 15일부터 12월 18일까지이며 강사료는 시간당 25,000원입니다. " * 3
        form = "응시원서\n성명: ______\n생년월일: ______\n주소: ______\n" * 40
        row = {
            **_row("pen_job:1186537"),
            "attachment_text": form,
            "attachments": [{"name": "응시원서(양식).hwp", "url": "https://example.go.kr/form.hwp"}],
            "attachment_meta": [{"name": "응시원서(양식).hwp", "chars": len(form), "full": True, "ok": True}],
            "extra": {"body_text": body},
            "guide": {"headline": "규칙 초안", "quick": {"who": "강사"}, "quality": {"ok": False, "attachment_chars": len(form)}},
        }
        db = FakeDb([row])
        payload = ai_refine.queue(db, limit=5, today=TODAY)
        self.assertEqual([item["id"] for item in payload["items"]], ["pen_job:1186537"])
        item = payload["items"][0]
        text = "".join(part["text"] for part in item["source_parts"])
        self.assertIn("12월 18일까지", text)  # 본문 — 예전에는 잃었다
        self.assertIn("시간당 25,000원", text)
        self.assertIn("응시원서", text)  # 첨부도 남는다
        # 서식 파일 목록은 그대로 보여 준다 — 서류 목록을 확인하는 데 쓴다
        self.assertEqual([f["name"] for f in item["source"]["files"]], ["응시원서(양식).hwp"])
        # 본문과 첨부를 합친 원문으로 확인표를 검증한다
        self.assertIsNone(ai_refine.receipt_problem(_item("pen_job:1186537", text=text), db.rows["pen_job:1186537"]))
        self.assertEqual(ai_refine.source_part(db, "pen_job:1186537", 1)["receipt"], item["source_parts"][0]["receipt"])

    def test_attachment_with_notice_document_is_not_doubled(self):
        """공고문처럼 내용이 듬뿍 담긴 첨부는 그대로 쓴다 — 본문을 덧붙이지 않는다."""
        body = "남문초등학교 기간제 강사 채용 공고입니다. 접수 기간은 12월 15일부터 12월 18일까지입니다. " * 3
        row = {
            **_row("pen_job:1186413"),
            "attachment_text": "가" * 800,
            "attachments": [{"name": "채용공고문.hwp", "url": "https://example.go.kr/notice.hwp"}],
            "attachment_meta": [{"name": "채용공고문.hwp", "chars": 800, "full": True, "ok": True}],
            "extra": {"body_text": body},
        }
        self.assertEqual(ai_refine.source_text(row), row["attachment_text"])

    def test_form_only_without_board_body_keeps_attachment(self):
        """본문이 없거나 상투어뿐이면 첨부만 쓴다(공백만 붙지 않게)."""
        form = "응시원서\n성명: ______\n" * 20
        row = {
            **_row("pen_job:1186538"),
            "attachment_text": form,
            "attachments": [{"name": "응시원서.hwp", "url": "https://example.go.kr/f.hwp"}],
            "extra": {"body_text": "붙임 참고"},
        }
        self.assertEqual(ai_refine.source_text(row), form)


class ApplyTest(unittest.TestCase):
    def test_new_row_is_published_only_after_ai_guide_passes(self):
        db = FakeDb([_row()])
        report = ai_refine.apply(db, {"items": [_item()]})
        self.assertEqual(report["published"], ["cbe_welfare:1"])
        row = db.rows["cbe_welfare:1"]
        self.assertEqual(row["status"], "published")
        self.assertEqual(row["guide"]["refined_by"], "ai")
        self.assertEqual(row["guide"]["content_hash"], "h1")
        # AI 가 안 쓴 칸(서식 링크)은 초안 값이 남는다
        self.assertEqual(row["guide"]["forms"][0]["name"], "붙임1.hwp")

    def test_failed_check_is_rejected_and_stays_hidden(self):
        db = FakeDb([_row()])
        report = ai_refine.apply(db, {"items": [_item(headline="<b>굵게</b>")]})
        self.assertEqual(report["counts"]["rejected"], 1)
        self.assertEqual(db.rows["cbe_welfare:1"]["status"], "pending")
        self.assertEqual(db.applied, [])

    def test_unknown_guide_key_is_rejected(self):
        report = ai_refine.apply(FakeDb([_row()]), {"items": [_item(forms=[])]})
        self.assertIn("forms", report["rejected"][0]["problems"][0])

    def test_changed_source_is_stale_not_overwritten(self):
        db = FakeDb([{**_row(), "content_hash": "h2"}])
        report = ai_refine.apply(db, {"items": [_item()]})
        self.assertEqual(report["stale"], ["cbe_welfare:1"])
        self.assertEqual(db.rows["cbe_welfare:1"]["status"], "pending")

    def test_skip_hides_pending_row_but_not_published(self):
        db = FakeDb([_row("s:new"), _row("s:live", status="published")])
        report = ai_refine.apply(db, {"skipped": [
            {"id": "s:new", "content_hash": "h1", "reason": "교직원 대상 아님"},
            {"id": "s:live", "content_hash": "h1"},
        ]})
        self.assertEqual(db.rows["s:new"]["status"], "skipped")
        self.assertEqual(db.rows["s:live"]["status"], "published")
        self.assertEqual(report["counts"]["rejected"], 1)

    def test_dry_run_writes_nothing(self):
        db = FakeDb([_row()])
        report = ai_refine.apply(db, {"items": [_item()]}, dry_run=True)
        self.assertEqual(report["applied"], ["cbe_welfare:1"])
        self.assertEqual(db.rows["cbe_welfare:1"]["status"], "pending")


class RulePathTest(unittest.TestCase):
    """규칙 경로(apply-refined)는 글을 공개로 올리지 못하고, AI 가 쓴 해설을 덮어쓰지 못한다."""

    def _rule_row(self, program_id: str) -> dict:
        return {**_row(program_id), "status": "published", "source": "s", "source_id": program_id}

    def test_new_row_goes_in_as_pending(self):
        db = FakeDb([])
        pipeline.apply_refined([self._rule_row("s:1")], db)
        self.assertEqual(db.upserts[0]["status"], "pending")

    def test_pending_row_is_not_promoted_by_rules(self):
        db = FakeDb([_row("s:1")])
        pipeline.apply_refined([self._rule_row("s:1")], db)
        self.assertNotIn("status", db.upserts[0])
        self.assertEqual(db.rows["s:1"]["status"], "pending")

    def test_ai_guide_is_not_overwritten(self):
        ai_guide = {"headline": "AI 가 쓴 해설", "refined_by": "ai", "content_hash": "h1", "attachment_hash": "a1"}
        db = FakeDb([_row("s:1", status="published", guide=ai_guide)])
        counts = pipeline.apply_refined([self._rule_row("s:1")], db)
        self.assertEqual(counts["kept_ai"], 1)
        self.assertEqual(db.applied, [])
        self.assertEqual(db.rows["s:1"]["guide"]["headline"], "AI 가 쓴 해설")

    def test_skipped_row_returns_to_pending_when_source_changes(self):
        self.assertIsNone(pipeline.upsert_status({"status": "published", "content_hash": "h1"},
                                                 {"status": "skipped", "content_hash": "h1"}))
        self.assertEqual(pipeline.upsert_status({"status": "published", "content_hash": "h2"},
                                                {"status": "skipped", "content_hash": "h1"}), "pending")

    def test_reopened_row_without_ai_guide_waits_for_ai(self):
        """마감됐던 글이 다시 열려도 AI 해설이 없으면 규칙 경로가 공개로 올리지 않는다."""
        self.assertEqual(pipeline.upsert_status({"status": "published"}, {"status": "expired"}), "pending")
        self.assertEqual(pipeline.upsert_status({"status": "published"}, {"status": "retired"}), "pending")
        self.assertEqual(pipeline.upsert_status({"status": "published"}, {"status": "expired", "refined_by": "ai"}), "published")
        self.assertEqual(pipeline.upsert_status({"status": "published"}, {"status": "published"}), "published")
        self.assertEqual(pipeline.upsert_status({"status": "expired"}, {"status": "published"}), "expired")


class PairTest(unittest.TestCase):
    """피클 경로(cli)와 Claude 경로(MCP)는 ai_refine.queue·apply 만 부른다 — 한쪽에만 판단을 넣지 않는다."""

    def test_cli_calls_core(self):
        self.assertIn("ai_refine.queue(", inspect.getsource(cli.cmd_ai_export))
        self.assertIn("ai_refine.apply(", inspect.getsource(cli.cmd_ai_apply))

    def test_mcp_calls_core_and_nothing_else(self):
        source = (SRC / "mcp_server.py").read_text(encoding="utf-8")
        self.assertIn(
            "return ai_refine.queue(_db(), limit=limit, budget_chars=budget_chars, inline_chars=ai_refine.INLINE_CHARS)",
            source,
        )
        self.assertIn("return ai_refine.source_part(_db(), id, part)", source)
        self.assertIn("return ai_refine.apply(_db(),", source)
        for word in ("quality", "pipeline", "refine."):
            self.assertNotIn(f"import {word}", source)
            self.assertNotIn(f"{word}check", source)

    def test_mcp_tools_register(self):
        try:
            from edu_data import mcp_server
        except ImportError:
            self.skipTest("mcp 패키지가 없다 (pip install 'mcp>=2.3,<3')")
        self.assertTrue(callable(mcp_server.refine_next) and callable(mcp_server.refine_save))
        self.assertTrue(callable(mcp_server.refine_source))

    def test_file_path_and_mcp_path_give_same_parts_and_same_result(self):
        """파일 경로(ai-export, 조각 전부)와 MCP 경로(refine_next + refine_source)는 같은 조각·같은 확인표를 준다."""
        text = _long(40_000)
        row = {**_row("s:long"), "attachment_text": text}
        by_file = ai_refine.queue(FakeDb([dict(row)]), today=TODAY)["items"][0]
        db = FakeDb([dict(row)])
        by_mcp = ai_refine.queue(db, limit=10, inline_chars=ai_refine.INLINE_CHARS, today=TODAY)["items"][0]
        fetched = [
            part if "text" in part else ai_refine.source_part(db, "s:long", part["n"])
            for part in by_mcp["source_parts"]
        ]
        self.assertEqual([(p["n"], p["receipt"], p["text"]) for p in fetched],
                         [(p["n"], p["receipt"], p["text"]) for p in by_file["source_parts"]])
        self.assertEqual({key: by_mcp[key] for key in by_mcp if key != "source_parts"},
                         {key: by_file[key] for key in by_file if key != "source_parts"})
        # 같은 결과(읽은 확인표 포함)를 저장하면 두 경로의 반영 결과가 같다
        item = {**_item("s:long", text=text), "receipts": [p["receipt"] for p in fetched]}
        now = dt.datetime(2026, 12, 8, tzinfo=dt.timezone.utc)
        self.assertEqual(ai_refine.apply(FakeDb([dict(row)]), {"items": [item]}, now=now),
                         ai_refine.apply(db, {"items": [item], "skipped": []}, now=now))
        self.assertEqual(db.rows["s:long"]["status"], "published")


class SourcePartsTest(unittest.TestCase):
    """원문은 자르지 않고 조각으로 나눠 싣는다 — 글자 수 예산으로 묶음을 끊고, 확인표로 끝까지 읽었는지 본다."""

    def _db(self, *sizes: int) -> FakeDb:
        # 조회수로 순서를 고정한다(앞에 준 글이 먼저)
        return FakeDb([
            {**_row(f"s:{index}"), "attachment_text": _long(size), "views": 100 - index}
            for index, size in enumerate(sizes)
        ])

    def test_item_carries_source_instead_of_attachment_text(self):
        text = _long(40_000)
        meta = [{"name": "지침.hwpx", "chars": 40_000, "full": True, "ok": True},
                {"name": "스캔.pdf", "chars": 0, "full": True, "ok": False, "warning": "텍스트를 찾지 못했습니다."}]
        row = {**_row(), "attachment_text": text, "attachment_meta": meta,
               "attachments": [{"name": "지침.hwpx", "url": "https://example.go.kr/a"}]}
        payload = ai_refine.queue(FakeDb([row]), today=TODAY)
        item = payload["items"][0]
        self.assertEqual(payload["schema"], "edu-data/refine-queue@2")
        self.assertNotIn("attachment_text", item)
        self.assertEqual(item["source"]["chars"], 40_000)
        self.assertEqual(item["source"]["parts"], len(item["source_parts"]))
        self.assertEqual([f["ok"] for f in item["source"]["files"]], [True, False])
        self.assertEqual("".join(part["text"] for part in item["source_parts"]), text)
        self.assertEqual([part["n"] for part in item["source_parts"]], list(range(1, len(item["source_parts"]) + 1)))
        self.assertIn("receipts", payload["spec"])

    def test_budget_long_row_goes_last_and_alone(self):
        # 2026-12-15: 예산을 넘는 큰 원문(약관·규정)은 **마지막 한 칸**으로만 — 짧은 글을 먼저 채운다
        payload = ai_refine.queue(self._db(400_000, 1_000, 1_000), limit=20, today=TODAY)
        self.assertEqual([item["id"] for item in payload["items"]], ["s:1", "s:2", "s:0"])
        self.assertEqual(payload["counts"]["exported"], 3)
        self.assertEqual(payload["counts"]["new"], 3)

    def test_long_row_does_not_crowd_out_short_ones(self):
        # 15만 자짜리 한 글이 예산 절반을 먼저 쓰지 않는다 — 짧은 글이 앞, 큰 글은 끝 한 칸
        payload = ai_refine.queue(self._db(150_000, 30_000, 30_000, 30_000), limit=20, today=TODAY)
        self.assertEqual([item["id"] for item in payload["items"]], ["s:1", "s:2", "s:3", "s:0"])

    def test_only_one_long_row_per_batch(self):
        payload = ai_refine.queue(self._db(150_000, 150_000, 1_000), limit=20, today=TODAY)
        self.assertEqual([item["id"] for item in payload["items"]], ["s:2", "s:0"], "큰 글은 한 묶음에 하나까지만")

    def test_budget_always_carries_at_least_one(self):
        payload = ai_refine.queue(self._db(50_000, 50_000), budget_chars=10, today=TODAY)
        self.assertEqual(len(payload["items"]), 1)

    def test_budget_fits_several_short_rows_and_limit_still_caps(self):
        db = self._db(100_000, 100_000, 90_000, 20_000)
        self.assertEqual([item["id"] for item in ai_refine.queue(db, today=TODAY)["items"]], ["s:0", "s:1", "s:2"])
        self.assertEqual(len(ai_refine.queue(db, limit=2, today=TODAY)["items"]), 2)
        self.assertEqual(len(ai_refine.queue(self._db(1_000, 1_000, 1_000), today=TODAY)["items"]), 3)

    def test_inline_chars_carries_text_only_up_to_the_limit(self):
        payload = ai_refine.queue(self._db(40_000, 5_000), inline_chars=20_000, today=TODAY)
        first, second = (item["source_parts"] for item in payload["items"])
        self.assertIn("text", first[0])
        self.assertTrue(all(set(part) == {"n"} for part in first[1:]), "한도 뒤의 조각은 번호만 — 확인표도 싣지 않는다")
        self.assertTrue(all(set(part) == {"n"} for part in second), "뒤 글의 짧은 조각만 골라 싣지 않는다")
        inlined = sum(len(part.get("text", "")) for item in payload["items"] for part in item["source_parts"])
        self.assertLessEqual(inlined, 20_000)
        self.assertEqual(payload["items"][0]["source"]["parts"], len(first))

    def test_source_part_returns_one_part(self):
        text = _long(40_000)
        db = FakeDb([{**_row("s:1"), "attachment_text": text}])
        expected = source.parts("s:1", text)
        got = ai_refine.source_part(db, "s:1", 2)
        self.assertEqual(got, {"id": "s:1", "n": 2, "of": len(expected),
                               "receipt": expected[1]["receipt"], "text": expected[1]["text"]})
        with self.assertRaises(ValueError):
            ai_refine.source_part(db, "s:1", len(expected) + 1)
        with self.assertRaises(ValueError):
            ai_refine.source_part(db, "s:none", 1)

    def test_apply_rejects_when_a_part_was_not_read(self):
        text = _long(40_000)
        db = FakeDb([{**_row("s:1"), "attachment_text": text}])
        receipts = _receipts("s:1", text)
        self.assertGreaterEqual(len(receipts), 3)
        for wrong in (receipts[:-1], [], list(reversed(receipts)), None):
            item = {**_item("s:1", text=text), "receipts": wrong}
            report = ai_refine.apply(db, {"items": [item]})
            self.assertEqual(report["applied"], [])
            self.assertIn("원문을 끝까지 읽지 않음", report["rejected"][0]["problems"][0])
        self.assertIn(f"{len(receipts) - 1}/{len(receipts)}", ai_refine.receipt_problem({"receipts": receipts[:-1]}, db.rows["s:1"]))
        self.assertEqual(db.rows["s:1"]["status"], "pending")
        self.assertEqual(ai_refine.apply(db, {"items": [_item("s:1", text=text)]})["published"], ["s:1"])

    def test_apply_needs_no_receipts_without_source_and_for_skips(self):
        guide = {"headline": "규칙 초안", "quick": {"who": "교원", "when": "12월"}, "quality": {"ok": True, "attachment_chars": 800}}
        db = FakeDb([{**_row("s:empty", guide=guide), "attachment_text": ""}, {**_row("s:skip"), "attachment_text": _long(40_000)}])
        item = _item("s:empty", text="")
        self.assertEqual(item["receipts"], [])
        report = ai_refine.apply(db, {"items": [item], "skipped": [{"id": "s:skip", "content_hash": "h1", "reason": "대상 아님"}]})
        self.assertEqual(report["applied"], ["s:empty"])
        self.assertEqual(db.rows["s:skip"]["status"], "skipped")

    def test_receipts_follow_the_source_now_in_db(self):
        """대기열을 받은 뒤 원문이 채워지면(리필) 옛 확인표로는 반영되지 않는다."""
        db = FakeDb([{**_row("s:1"), "attachment_text": "가" * 800}])
        item = _item("s:1")
        db.rows["s:1"]["attachment_text"] = _long(40_000)
        self.assertEqual(ai_refine.apply(db, {"items": [item]})["counts"]["rejected"], 1)


class RefillEligibilityTest(unittest.TestCase):
    """이미 공개된 글은 전문이 채워진 뒤에만 다시 쓴다 — 잘린 원문으로 AI 를 돌리지 않는다."""

    OLD = {"attachments": [{"name": "지침.hwpx", "url": "https://example.go.kr/a"}],
           "attachment_meta": [{"name": "지침.hwpx", "chars": 8000}]}
    FULL = {"attachments": [{"name": "지침.hwpx", "url": "https://example.go.kr/a"}],
            "attachment_meta": [{"name": "지침.hwpx", "chars": 30000, "full": True, "ok": True}]}

    def test_changed_and_upgrade_wait_for_full_source_but_new_does_not(self):
        ai_old = {"refined_by": "ai", "content_hash": "h1", "attachment_hash": "old"}
        db = FakeDb([
            {**_row("s:new"), **self.OLD},
            {**_row("s:upgrade-old", status="published"), **self.OLD},
            {**_row("s:changed-old", status="published", guide=ai_old), **self.OLD},
            {**_row("s:upgrade-full", status="published"), **self.FULL},
            {**_row("s:changed-full", status="published", guide=ai_old), **self.FULL},
            {**_row("s:unread", status="published"), "attachments": self.OLD["attachments"], "attachment_meta": []},
            {**_row("s:closed-old", status="published"), **self.OLD, "apply_end": "2026-12-01"},
        ])
        payload = ai_refine.queue(db, today=TODAY)
        self.assertEqual([(item["id"], item["reason"]) for item in payload["items"]],
                         [("s:new", "new"), ("s:changed-full", "changed"), ("s:upgrade-full", "upgrade")])
        self.assertEqual(payload["counts"]["source_pending"], 3, "마감된 글은 리필 대상이 아니다")
        self.assertEqual(payload["counts"]["upgrade"], 1)


class StaleEditionTest(unittest.TestCase):
    """지난 연도판 — 같은 소스에서 연도만 다른 같은 제목의 최신판이 이미 보이면 대기열에서 빼고 skipped (2026-12-15).

    2026-12-15 실제: 충북 `cbe_welfare:1544593·1544594`(2025년판)가 공개된 뒤 2026년판(`1569969`·`1569970`)이
    이미 공개돼 있어 사람이 손으로 내렸다. 다음 수집에도 같은 일이 생기지 않게 규칙으로 옮긴다.
    """

    def _db(self):
        return FakeDb([
            {**_row("pub-2026", status="published"), "name": "2026년 교육공무직원 맞춤형복지 운영계획", "source": "cbe_welfare"},
            {**_row("pending-2025"), "name": "2025년 교육공무직원 맞춤형복지 운영계획", "source": "cbe_welfare"},
            {**_row("pending-2027"), "name": "2027년 교육공무직원 맞춤형복지 운영계획", "source": "cbe_welfare"},
            # 다른 교육청의 같은 제목 — 구판으로 보지 않는다
            {**_row("pending-other-office"), "name": "2024년 교육공무직원 맞춤형복지 운영계획", "source": "sen_welfare"},
        ])

    def test_stale_edition_detected(self):
        db = self._db()
        self.assertEqual(ai_refine.stale_editions(db.program_states()), {"pending-2025"})

    def test_stale_edition_is_skipped_and_not_queued(self):
        db = self._db()
        payload = ai_refine.queue(db, today=TODAY)
        queued = [item["id"] for item in payload["items"]]
        self.assertIn("pending-2027", queued, "최신판은 대기열에 남는다")
        self.assertNotIn("pending-2025", queued, "지난 연도판은 대기열에서 빠진다")
        self.assertEqual(db.rows["pending-2025"]["status"], "skipped", "지난 연도판은 내린다")
        self.assertEqual(payload["counts"]["stale_edition"], 1)

    def test_edition_key_needs_year_and_title(self):
        self.assertIsNone(ai_refine.edition_key("맞춤형복지 운영계획"))
        self.assertIsNone(ai_refine.edition_key("2026년 지침"))
        self.assertEqual(ai_refine.edition_key("2026년 교육공무직원 맞춤형복지 운영계획")[1], 2026)


class AmendedNoticeTest(unittest.TestCase):
    """수정·재공고가 새로 보이면 같은 학교·직무·마감일의 옛 공고를 내린다 (2026-12-19 상당중 사례)."""

    OLD = "2027학년도 상당중학교 자유학기제 주제선택 프로그램 개인위탁 운영자 채용"
    NEW = "2027학년도 상당중학교 자유학기 개인위탁 운영자 모집 공고(수정)"

    def _states_db(self):
        return FakeDb([
            {**_row("pen_job:1186789", status="published"), "name": self.OLD, "source": "pen_job",
             "apply_end": "2026-12-24", "posted_at": "2026-12-16"},
            {**_row("pen_job:1186907", status="published"), "name": self.NEW, "source": "pen_job",
             "apply_end": "2026-12-24", "posted_at": "2026-12-17"},
            # 같은 학교라도 마감일이 다르면 다른 모집이다
            {**_row("pen_job:1187000", status="published"), "name": self.OLD, "source": "pen_job",
             "apply_end": "2026-12-26", "posted_at": "2026-12-15"},
            # 다른 학교의 같은 직무·마감일은 건드리지 않는다
            {**_row("pen_job:1187001", status="published"),
             "name": "2027학년도 장평중학교 자유학기제 주제선택 프로그램 개인위탁 운영자 채용", "source": "pen_job",
             "apply_end": "2026-12-24", "posted_at": "2026-12-15"},
            # 같은 학교·마감일이라도 직무가 겹치지 않으면 다른 공고다
            {**_row("pen_job:1187002", status="published"),
             "name": "2027학년도 상당중학교 조리실무사 채용", "source": "pen_job",
             "apply_end": "2026-12-24", "posted_at": "2026-12-15"},
            # 다른 소스는 건드리지 않는다
            {**_row("sen_welfare:1187003", status="published"), "name": self.OLD, "source": "sen_welfare",
             "apply_end": "2026-12-24", "posted_at": "2026-12-15"},
        ])

    def test_old_notice_is_marked_stale_and_expired(self):
        db = self._states_db()
        states = db.program_states()
        self.assertEqual(ai_refine.superseded_editions(states), {"pen_job:1186789": "pen_job:1186907"})
        self.assertIn("pen_job:1186789", ai_refine.stale_editions(states))
        payload = ai_refine.queue(db, today=TODAY)
        self.assertEqual(db.rows["pen_job:1186789"]["status"], "expired", "옛 공개 글은 expired 로 내린다")
        self.assertEqual(payload["counts"]["superseded"], 1)
        for untouched in ("pen_job:1186907", "pen_job:1187000", "pen_job:1187001", "pen_job:1187002", "sen_welfare:1187003"):
            self.assertEqual(db.rows[untouched]["status"], "published", untouched)

    def test_publishing_amendment_expires_old_notice(self):
        old = {**_row("pen_job:1186789", status="published"), "name": self.OLD, "source": "pen_job",
               "apply_end": "2026-12-24", "posted_at": "2026-12-16"}
        new = {**_row("pen_job:1186907", status="pending"), "name": self.NEW, "source": "pen_job",
               "apply_end": "2026-12-24", "posted_at": "2026-12-17"}
        db = FakeDb([old, new])
        report = ai_refine.apply(db, {"items": [_item("pen_job:1186907")]})
        self.assertEqual(report["published"], ["pen_job:1186907"])
        self.assertEqual(report["superseded"], ["pen_job:1186789"])
        self.assertEqual(db.rows["pen_job:1186789"]["status"], "expired")
        self.assertEqual(db.rows["pen_job:1186907"]["status"], "published")

    def test_single_job_token_title_still_matches(self):
        # 'OO고등학교 기간제교사 채용' ↔ '… 채용 공고(수정)' — 직무 낱말이 하나뿐이어도 같은 공고다
        states = [
            {**_row("pen_job:1", status="published"), "name": "2027학년도 상당고등학교 기간제교사 채용", "source": "pen_job",
             "apply_end": "2026-12-24", "posted_at": "2026-12-16"},
            {**_row("pen_job:2", status="published"), "name": "2027학년도 상당고등학교 기간제교사 채용 공고(수정)", "source": "pen_job",
             "apply_end": "2026-12-24", "posted_at": "2026-12-17"},
            # 직무가 다른 공고·다른 학교 공고는 건드리지 않는다
            {**_row("pen_job:3", status="published"), "name": "2027학년도 상당고등학교 조리실무사 채용", "source": "pen_job",
             "apply_end": "2026-12-24", "posted_at": "2026-12-15"},
            {**_row("pen_job:4", status="published"), "name": "2027학년도 다른고등학교 기간제교사 채용 공고(수정)", "source": "pen_job",
             "apply_end": "2026-12-24", "posted_at": "2026-12-17"},
        ]
        self.assertEqual(ai_refine.superseded_editions(states), {"pen_job:1": "pen_job:2"})


if __name__ == "__main__":
    unittest.main()
