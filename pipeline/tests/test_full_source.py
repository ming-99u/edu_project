"""원문 전문 저장 + 조각으로 나눠 읽기 + 나눠 도는 리필 (2026-12-08).

  1) source — 조각을 이어 붙이면 원문이고, 확인표는 그 조각의 글자를 받아야만 알 수 있다
  2) enrich — 읽을 수 있는 첨부를 전부, 자르지 않고 읽는다. 처리한 파일에는 full 이 붙는다
  3) 규칙 초안 — 전문이 들어와도 예전(앞 8,000자)과 같은 결과를 낸다
  4) source-refill — 전문이 아닌 글만, 한 번에 조금씩, 상태는 DB 에 남아 이어서 돈다
  5) Supabase — 전문이 든 행을 크게 묶어 읽지 않는다
"""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import pathlib
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import ai_refine, attachments, cli, enrich, models, pipeline, refine, source  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402
from edu_data.supabase import Supabase  # noqa: E402

TODAY = dt.date(2026, 12, 8)


def long_text(n: int, mark: str = "가") -> str:
    paragraph = mark * 499 + "\n"
    return (paragraph * (n // 500 + 1))[:n]


# ── 1) source ───────────────────────────────────────────────
class SplitTest(unittest.TestCase):
    def test_joined_parts_equal_the_source_and_fit_the_limit(self):
        text = "\n\n".join(f"{index}. " + "지침 본문 " * (index % 40 + 1) for index in range(4_000))
        pieces = source.split(text)
        self.assertGreater(len(pieces), 3)
        self.assertEqual("".join(pieces), text)
        self.assertTrue(all(len(piece) <= source.PART_CHARS for piece in pieces))
        # 문단(빈 줄) 경계에서 끊는다 — 마지막 조각 말고는 빈 줄로 끝난다
        self.assertTrue(all(piece.endswith("\n\n") for piece in pieces[:-1]))

    def test_falls_back_to_newline_then_cuts_only_the_long_paragraph(self):
        lines = "\n".join("줄" * 900 for _ in range(40))
        pieces = source.split(lines)
        self.assertEqual("".join(pieces), lines)
        self.assertTrue(all(piece.endswith("\n") for piece in pieces[:-1]))
        one = "가" * (source.PART_CHARS * 2 + 10)
        self.assertEqual([len(piece) for piece in source.split(one)], [source.PART_CHARS, source.PART_CHARS, 10])

    def test_short_and_empty(self):
        self.assertEqual(source.split("짧은 공고문"), ["짧은 공고문"])
        self.assertEqual(source.split(""), [])
        self.assertEqual(source.split(" \n\n "), [])
        # 공백뿐인 조각은 버린다 — 이어 붙이면 공백만 다르다
        text = "가" * source.PART_CHARS + "\n\n"
        self.assertEqual(re.sub(r"\s+", "", "".join(source.split(text))), "가" * source.PART_CHARS)


class ReceiptTest(unittest.TestCase):
    def test_receipt_depends_on_id_number_and_text(self):
        base = source.receipt("s:1", 1, "본문")
        self.assertEqual(base, source.receipt("s:1", 1, "본문"))
        self.assertRegex(base, r"^[0-9a-f]{10}$")
        self.assertEqual(len({base, source.receipt("s:2", 1, "본문"), source.receipt("s:1", 2, "본문"),
                              source.receipt("s:1", 1, "본문.")}), 4)

    def test_parts_are_numbered_from_one(self):
        text = long_text(40_000)
        found = source.parts("s:1", text)
        self.assertEqual([part["n"] for part in found], list(range(1, len(found) + 1)))
        self.assertEqual([part["text"] for part in found], source.split(text))
        self.assertEqual(found[1]["receipt"], source.receipt("s:1", 2, found[1]["text"]))
        self.assertEqual(source.parts("s:1", ""), [])


class InfoTest(unittest.TestCase):
    def test_info_lists_files_and_truncation(self):
        text = long_text(40_000)
        info = source.info(text, [
            {"name": "지침.hwpx", "chars": 39_000, "full": True, "ok": True, "truncated": True},
            {"name": "스캔.pdf", "full": True, "ok": False, "warning": "텍스트를 찾지 못했습니다."},
            {"name": "옛글.hwp", "chars": 8_000},  # 옛 meta — ok 칸이 없으면 warning 유무로 본다
            {"name": "옛실패.hwp", "warning": "내려받지 못했습니다."},
        ])
        self.assertEqual(info["chars"], 40_000)
        self.assertEqual(info["parts"], len(source.split(text)))
        self.assertTrue(info["truncated"])
        self.assertEqual([item["ok"] for item in info["files"]], [True, False, True, False])
        self.assertEqual(info["files"][0], {"name": "지침.hwpx", "chars": 39_000, "ok": True})
        self.assertEqual(info["files"][1]["warning"], "텍스트를 찾지 못했습니다.")
        self.assertEqual(source.info("", []), {"chars": 0, "parts": 0, "files": [], "truncated": False})

    def test_is_full(self):
        files = [{"name": "a.hwp", "url": "https://example.go.kr/a"}]
        self.assertTrue(source.is_full({"attachments": [], "attachment_meta": []}), "첨부가 없는 글")
        self.assertTrue(source.is_full({}))
        self.assertFalse(source.is_full({"attachments": files, "attachment_meta": []}), "아직 못 읽은 글")
        self.assertFalse(source.is_full({"attachments": files, "attachment_meta": [{"name": "a.hwp", "chars": 8000}]}), "옛 한도로 읽은 글")
        self.assertFalse(source.is_full({"attachments": files, "attachment_meta": [{"full": True}, {"chars": 1}]}))
        self.assertTrue(source.is_full({"attachments": files, "attachment_meta": [{"full": True, "ok": False, "warning": "스캔본"}]}))


# ── 2) enrich ───────────────────────────────────────────────
def program(names: list[str], source_id: str = "1") -> NormalizedProgram:
    return NormalizedProgram(
        source="cbe_welfare",
        source_id=source_id,
        name="2026년 맞춤형복지 운영계획",
        url="https://cutis.cbe.go.kr/x?nttSn=1",
        region="충북",
        summary="맞춤형복지제도 운영계획",
        attachments=[{"name": name, "url": f"https://cutis.cbe.go.kr/upload/{index}"} for index, name in enumerate(names)],
    )


@contextlib.contextmanager
def fake_files(texts: dict[str, str]):
    """첨부 내려받기·추출을 가짜로 — 이름별 본문. 본문이 None 이면 내려받기 실패, "" 이면 글자가 없는 파일(스캔본)."""
    downloaded: list[str] = []

    def download(_program, attachment, _config):
        downloaded.append(attachment["name"])
        if texts.get(attachment["name"]) is None:
            return None, attachment["url"], "첨부 요청이 실패했습니다(HTTP 500)"
        return b"%PDF-" + attachment["name"].encode("utf-8"), attachment["url"], None

    real = attachments.extract_text

    def extract(filename, data, **kwargs):
        with mock.patch.object(attachments, "extract_pdf", return_value=attachments.Extraction(text=texts[filename], method="fake")):
            return real(filename, data, **kwargs)

    with mock.patch.object(enrich, "_download", side_effect=download), mock.patch.object(attachments, "extract_text", side_effect=extract):
        yield downloaded


class EnrichFullTest(unittest.TestCase):
    def test_reads_every_attachment_without_cutting(self):
        texts = {"공고문.pdf": long_text(30_000, "가"), "붙임1 서식.pdf": long_text(20_000, "나"), "붙임2 별표.pdf": long_text(9_000, "다")}
        item = program(list(texts))
        with fake_files(texts):
            stats = enrich.enrich([item])
        self.assertEqual(stats.ok, 1)
        for name, text in texts.items():
            self.assertIn(f"[{name}]\n{text.rstrip()}", item.attachment_text)
        self.assertGreater(len(item.attachment_text), 59_000)
        self.assertEqual([(meta["full"], meta["ok"], meta["chars"]) for meta in item.attachment_meta],
                         [(True, True, 30_000), (True, True, 20_000), (True, True, 9_000)])
        self.assertTrue(source.is_full(item.to_dict()))
        # 저장 모양에서도 잘리지 않고, 해시는 전문 기준이다
        row = pipeline.program_to_row(item)
        self.assertEqual(row["attachment_text"], item.attachment_text)
        other = program(list(texts))
        with fake_files({**texts, "붙임2 별표.pdf": long_text(9_000, "다")[:-1] + "라"}):
            enrich.enrich([other])
        self.assertNotEqual(item.attachment_hash(), other.attachment_hash(), "뒤쪽만 바뀌어도 해시가 바뀐다")

    def test_same_document_in_two_formats_is_read_once(self):
        texts = {"공고문.hwp": "한글 본문 " * 100, "공고문.pdf": "PDF 본문 " * 100, "신청서.pdf": "서식 " * 100}
        item = program(list(texts))
        with fake_files(texts) as downloaded:
            enrich.enrich([item])
        self.assertEqual(downloaded, ["공고문.hwp", "신청서.pdf"])
        self.assertNotIn("PDF 본문", item.attachment_text)
        self.assertTrue(source.is_full(item.to_dict()))

    def test_next_format_is_read_when_the_first_fails(self):
        texts = {"공고문.hwp": None, "공고문.pdf": "PDF 본문 " * 100}
        item = program(list(texts))
        with fake_files(texts) as downloaded:
            enrich.enrich([item])
        self.assertEqual(downloaded, ["공고문.hwp", "공고문.pdf"])
        self.assertIn("PDF 본문", item.attachment_text)
        self.assertEqual([(meta["full"], meta["ok"]) for meta in item.attachment_meta], [(True, False), (True, True)])
        self.assertIn("HTTP 500", item.attachment_meta[0]["warning"])

    def test_unreadable_file_is_marked_full_but_not_ok(self):
        item = program(["스캔.pdf"])
        with fake_files({"스캔.pdf": ""}):
            stats = enrich.enrich([item])
        self.assertEqual((stats.ok, stats.failed), (0, 1))
        self.assertEqual(item.attachment_text, "")
        meta = item.attachment_meta[0]
        self.assertEqual((meta["full"], meta["ok"]), (True, False))
        self.assertTrue(meta["warning"])

    def test_file_count_and_char_limits_are_only_guards(self):
        self.assertEqual((enrich.MAX_FILES, attachments.MAX_TEXT_CHARS, models.MAX_ATTACHMENT_CHARS), (12, 300_000, 600_000))
        self.assertEqual(enrich.AttachConfig().max_files, 12)
        self.assertEqual(enrich.AttachConfig().max_chars, 600_000)
        names = [f"붙임{index}.pdf" for index in range(14)]
        item = program(names)
        with fake_files({name: f"{name} 본문 " * 50 for name in names}) as downloaded:
            enrich.enrich([item])
        self.assertEqual(len(downloaded), 12)
        self.assertFalse(any(meta.get("truncated") for meta in item.attachment_meta))

    def test_truncated_is_recorded_when_a_guard_is_hit(self):
        # 파일당 상한
        item = program(["긴지침.pdf"])
        with fake_files({"긴지침.pdf": "가" * (attachments.MAX_TEXT_CHARS + 500)}):
            enrich.enrich([item])
        self.assertTrue(item.attachment_meta[0]["truncated"])
        self.assertTrue(source.info(item.attachment_text, item.attachment_meta)["truncated"])
        # 합계 상한 — 넘친 파일에 표시가 남는다
        item = program(["a.pdf", "b.pdf"])
        with fake_files({"a.pdf": "가" * 800, "b.pdf": "나" * 800}):
            enrich.enrich([item], config=enrich.AttachConfig(max_chars=1_000))
        self.assertEqual([bool(meta.get("truncated")) for meta in item.attachment_meta], [False, True])
        self.assertLessEqual(len(item.attachment_text), 1_001)

    def test_row_skipped_by_time_budget_is_not_marked_full(self):
        """시간 예산에 걸려 못 읽은 글 — meta 가 비어 전문이 아닌 글로 남는다(다음 수집·source-refill 이 채운다)."""
        item = program(["공고문.pdf"])
        with fake_files({"공고문.pdf": "본문 " * 100}) as downloaded:
            stats = enrich.enrich([item], config=enrich.AttachConfig(budget_seconds=-1))
        self.assertEqual(downloaded, [])
        self.assertEqual(stats.skipped, 1)
        self.assertEqual(item.attachment_meta, [])
        self.assertFalse(source.is_full(item.to_dict()))


# ── 3) 규칙 초안은 예전과 같다 ──────────────────────────────
HEAD = """2026년 맞춤형복지제도 운영계획

4. 적용 대상
❍ 충청북도교육감 소속 공무원

추진절차
① 재직기간 중 건강검진 완료 ② (붙임3) 내 [서식2] 신청서 및
③ 증빙자료 확인 ④ 점수배정 내부결재
"""
TAIL = "\n\n제출서류: 뒤쪽에만있는서류\n신청기간: 2031. 1. 2. ~ 2031. 1. 9.\n지원금액: 9,999,000원\n"


def _stable(guide: dict) -> dict:
    """비교할 때 시각만 뺀다."""
    out = json.loads(json.dumps(guide, ensure_ascii=False))
    out.pop("refined_at", None)
    (out.get("quality") or {}).pop("checked_at", None)
    return out


class RuleDraftUnchangedTest(unittest.TestCase):
    def _full_text(self) -> str:
        return "[지침.pdf]\n" + HEAD + long_text(30_000, "가") + TAIL

    def test_rule_text_is_the_old_stored_shape(self):
        full = self._full_text()
        self.assertEqual(models.RULE_CHARS, 8_000)
        self.assertEqual(models.rule_text(full), full[:8_000].rstrip() + "…")
        self.assertEqual(models.rule_text(models.rule_text(full)), models.rule_text(full))
        self.assertEqual(models.rule_text("짧은 글"), "짧은 글")
        self.assertEqual(models.rule_text(None), "")

    def test_build_guide_sees_only_the_first_rule_chars(self):
        full = self._full_text()
        base = {"id": "cbe_welfare:1", "name": "2026년 맞춤형복지 운영계획", "summary": "맞춤형복지제도 운영계획",
                "provider": "충청북도교육청", "attachments": [{"name": "지침.pdf", "url": "https://example.go.kr/a.pdf"}]}
        at = dt.datetime(2026, 12, 8, tzinfo=dt.timezone.utc)
        before = refine.build_guide({**base, "attachment_text": models.rule_text(full)}, generated_at=at)
        after = refine.build_guide({**base, "attachment_text": full}, generated_at=at)
        self.assertEqual(_stable(after), _stable(before))
        self.assertTrue(after.get("practice"), "앞부분의 절차는 그대로 뽑힌다")
        self.assertNotIn("뒤쪽에만있는서류", json.dumps(after, ensure_ascii=False))

    def test_row_body_quality_and_calc_see_the_same_amount(self):
        full = self._full_text()
        old = NormalizedProgram(source="cbe_welfare", source_id="1", name="2026년 맞춤형복지 운영계획", region="충북",
                                summary="운영계획", attachment_text=models.rule_text(full))
        new = NormalizedProgram(source="cbe_welfare", source_id="1", name="2026년 맞춤형복지 운영계획", region="충북",
                                summary="운영계획", attachment_text=full)
        at = dt.datetime(2026, 12, 8, tzinfo=dt.timezone.utc)
        old_row = pipeline.program_to_row(old, guide=refine.build_guide(old.to_dict(), generated_at=at))
        new_row = pipeline.program_to_row(new, guide=refine.build_guide(new.to_dict(), generated_at=at))
        self.assertEqual(new_row["content_html"], old_row["content_html"])
        self.assertEqual(_stable(new_row["guide"]), _stable(old_row["guide"]))
        self.assertEqual(new_row["guide"]["quality"]["attachment_chars"], len(models.rule_text(full)))
        self.assertEqual(new_row["attachment_text"], full, "저장되는 원문은 전문이다")
        self.assertEqual(len(new_row["attachment_text"]), len(full))

    def test_practice_text_still_comes_from_the_first_40000_chars(self):
        late = long_text(60_000) + "\n청구 절차\n① 뒤쪽신청 ② 뒤쪽결재 ③ 뒤쪽지급\n"
        text = HEAD + late
        item = program(["지침.pdf"])
        with fake_files({"지침.pdf": text}):
            enrich.enrich([item])
        self.assertIn("뒤쪽결재", item.attachment_text, "전문에는 뒤쪽 절차까지 있다")
        self.assertEqual(item.practice_text, "[지침.pdf]\n" + enrich.practice_slice(text[:40_000].rstrip() + "…"))
        self.assertNotIn("뒤쪽결재", item.practice_text)

    def test_calc_rules_detect_from_the_same_amount(self):
        from edu_data import calc_rules

        points = "기본점수 1,000점 배우자 100점 직계존속 50점 첫째 자녀 50점\n"
        base = {"id": "cbe_welfare:1", "name": "2026년 맞춤형복지 운영계획", "region": "충북", "posted_at": "2026-01-05"}
        strip = lambda found: [{k: v for k, v in item.items() if k != "detected_at"} for item in found]  # noqa: E731
        # 앞 8,000자 안의 점수는 예전처럼 뽑힌다
        head = {**base, "attachment_text": points + self._full_text()}
        found = calc_rules.detect_rows([head])
        self.assertEqual(found[0]["payload"]["base"], 1000)
        self.assertEqual(strip(found), strip(calc_rules.detect_rows([{**head, "attachment_text": models.rule_text(head["attachment_text"])}])))
        # 8,000자 뒤에만 있는 점수는 예전에도 못 봤다 — 전문이 저장돼도 새 후보가 생기지 않는다
        tail = {**base, "attachment_text": self._full_text() + points}
        self.assertTrue(calc_rules.extract(tail).get("base"))
        self.assertEqual(calc_rules.detect_rows([tail]), [])


# ── 4) source-refill ────────────────────────────────────────
class RefillDb:
    """DB 흉내 — 상태 조회(큰 칸 없이)·행 읽기·조건부 쓰기."""

    def __init__(self, rows: list[dict]):
        self.rows = {row["id"]: row for row in rows}
        self.patches: list[tuple[str, dict]] = []

    def program_states(self, ids=None):
        keys = ("id", "status", "views", "apply_end", "content_hash", "attachment_hash", "attachments", "attachment_meta")
        return [
            {**{key: row.get(key) for key in keys},
             "refined_by": (row.get("guide") or {}).get("refined_by"),
             "ai_content_hash": (row.get("guide") or {}).get("content_hash"),
             "ai_attachment_hash": (row.get("guide") or {}).get("attachment_hash")}
            for row in self.rows.values()
        ]

    def programs_by_ids(self, ids):
        return [dict(self.rows[i]) for i in ids if i in self.rows]

    def patch_program(self, program_id, fields, *, content_hash):
        row = self.rows.get(program_id)
        if row is None or row.get("content_hash") != content_hash:
            return False
        row.update(fields)
        self.patches.append((program_id, fields))
        return True


def db_row(source_id: str, *, status: str = "published", views: int = 0, name: str = "공고문.pdf", **extra) -> dict:
    return {
        "id": f"cbe_welfare:{source_id}",
        "source": "cbe_welfare",
        "source_id": source_id,
        "name": f"지침 {source_id}",
        "url": "https://cutis.cbe.go.kr/x",
        "status": status,
        "views": views,
        "content_hash": "h1",
        "attachment_hash": "old",
        "attachment_text": "옛 발췌 2,500자…",
        "attachments": [{"name": name, "url": f"https://cutis.cbe.go.kr/upload/{source_id}"}],
        "attachment_meta": [{"name": name, "chars": 8_000}],
        **extra,
    }


class RefillTest(unittest.TestCase):
    FULL_META = [{"name": "공고문.pdf", "chars": 30_000, "full": True, "ok": True}]

    def _db(self) -> RefillDb:
        return RefillDb([
            db_row("low", views=1),
            db_row("high", views=50),
            db_row("pending", status="pending", views=0),
            db_row("done", views=99, attachment_meta=self.FULL_META),
            db_row("closed", views=99, apply_end="2026-12-01"),
            db_row("retired", status="retired", views=99),
            db_row("nofile", views=99, attachments=[], attachment_meta=[]),
            db_row("unread", views=10, attachment_meta=[]),
        ])

    def test_targets_are_rows_without_full_source_pending_first_then_views(self):
        targets = pipeline.refill_targets(self._db().program_states(), today=TODAY)
        self.assertEqual([state["id"].split(":")[1] for state in targets], ["pending", "high", "unread", "low"])

    def test_runs_in_small_batches_and_continues_from_db_state(self):
        db = self._db()
        full = long_text(30_000)
        with fake_files({"공고문.pdf": full}):
            first = pipeline.source_refill(db, limit=2, today=TODAY)
            self.assertEqual(first["filled"], ["cbe_welfare:pending", "cbe_welfare:high"])
            self.assertEqual((first["failed"], first["remaining"]), ([], 2))
            second = pipeline.source_refill(db, limit=2, today=TODAY)
            self.assertEqual(second["filled"], ["cbe_welfare:unread", "cbe_welfare:low"])
            self.assertEqual(second["remaining"], 0)
            third = pipeline.source_refill(db, limit=2, today=TODAY)
        self.assertEqual((third["filled"], third["failed"], third["remaining"]), ([], [], 0))
        row = db.rows["cbe_welfare:high"]
        self.assertEqual(row["attachment_text"], "[공고문.pdf]\n" + full.rstrip())
        self.assertTrue(source.is_full(row))
        self.assertNotEqual(row["attachment_hash"], "old")
        self.assertEqual(row["attachment_hash"], pipeline.row_to_program(row).attachment_hash(), "해시는 전문 기준")
        self.assertEqual(db.rows["cbe_welfare:done"]["attachment_text"], "옛 발췌 2,500자…", "대상이 아닌 글은 건드리지 않는다")

    def test_refilled_ai_row_returns_to_the_ai_queue_as_changed(self):
        ai = {"refined_by": "ai", "content_hash": "h1", "attachment_hash": "old", "headline": "AI 해설"}
        db = RefillDb([db_row("ai", guide=ai)])
        self.assertEqual(ai_refine.pick(db.program_states(), 0, today=TODAY), [], "전문이 채워지기 전에는 대기열에 없다")
        with fake_files({"공고문.pdf": long_text(30_000)}):
            pipeline.source_refill(db, today=TODAY)
        self.assertEqual([why for _, why in ai_refine.pick(db.program_states(), 0, today=TODAY)], ["changed"])

    def test_unreadable_row_is_retried_three_times_before_it_is_given_up(self):
        """일시적인 내려받기 실패 한 번으로 잘린 발췌가 '전문'으로 굳지 않는다 — 3번째 실패에서야 그만둔다."""
        self.assertEqual(source.REFILL_TRIES, 3)
        db = RefillDb([db_row("broken")])
        with fake_files({"공고문.pdf": None}) as downloaded:
            for tries in (1, 2):
                report = pipeline.source_refill(db, today=TODAY)
                self.assertEqual((report["filled"], report["failed"], report["retry"], report["remaining"]),
                                 ([], [], ["cbe_welfare:broken"], 1))
                meta = db.rows["cbe_welfare:broken"]["attachment_meta"][0]
                self.assertEqual((meta.get("full"), meta["ok"], meta["tries"]), (None, False, tries))
                self.assertIn("HTTP 500", meta["warning"])
                self.assertFalse(source.is_full(db.rows["cbe_welfare:broken"]), "아직 리필 대상이다")
                self.assertEqual(len(pipeline.refill_targets(db.program_states(), today=TODAY)), 1)
                self.assertEqual(ai_refine.pick(db.program_states(), 0, today=TODAY), [], "AI 대기열에는 오르지 않는다")
            third = pipeline.source_refill(db, today=TODAY)
            fourth = pipeline.source_refill(db, today=TODAY)
        self.assertEqual((third["filled"], third["failed"], third["retry"], third["remaining"]), ([], ["cbe_welfare:broken"], [], 0))
        self.assertEqual((fourth["failed"], fourth["retry"]), ([], []))
        self.assertEqual(len(downloaded), 3, "세 번까지만 받는다")
        row = db.rows["cbe_welfare:broken"]
        meta = row["attachment_meta"][0]
        self.assertEqual((meta["full"], meta["ok"], meta["tries"]), (True, False, 3))
        self.assertEqual(pipeline.refill_targets(db.program_states(), today=TODAY), [])
        self.assertEqual((row["attachment_text"], row["attachment_hash"]), ("옛 발췌 2,500자…", "old"), "있던 본문은 지우지 않는다")

    def test_retry_that_succeeds_leaves_the_targets_at_once(self):
        db = RefillDb([db_row("flaky")])
        with fake_files({"공고문.pdf": None}):
            pipeline.source_refill(db, today=TODAY)
        self.assertEqual(db.rows["cbe_welfare:flaky"]["attachment_meta"][0]["tries"], 1)
        full = long_text(30_000)
        with fake_files({"공고문.pdf": full}):
            report = pipeline.source_refill(db, today=TODAY)
        self.assertEqual((report["filled"], report["retry"], report["remaining"]), (["cbe_welfare:flaky"], [], 0))
        row = db.rows["cbe_welfare:flaky"]
        self.assertEqual(row["attachment_meta"], [{**row["attachment_meta"][0], "full": True, "ok": True}])
        self.assertNotIn("tries", row["attachment_meta"][0])
        self.assertEqual(row["attachment_text"], "[공고문.pdf]\n" + full.rstrip())
        self.assertEqual(pipeline.refill_targets(db.program_states(), today=TODAY), [])

    def test_row_with_one_unread_file_keeps_what_it_read_and_stays_a_target(self):
        row = db_row("mixed")
        row["attachments"].append({"name": "별표.pdf", "url": "https://cutis.cbe.go.kr/upload/extra"})
        db = RefillDb([row])
        full = long_text(30_000)
        with fake_files({"공고문.pdf": full, "별표.pdf": None}):
            report = pipeline.source_refill(db, today=TODAY)
        self.assertEqual((report["filled"], report["retry"]), ([], ["cbe_welfare:mixed"]))
        saved = db.rows["cbe_welfare:mixed"]
        self.assertEqual(saved["attachment_text"], "[공고문.pdf]\n" + full.rstrip())
        self.assertEqual([(m.get("full"), m["ok"], m.get("tries")) for m in saved["attachment_meta"]], [(True, True, None), (None, False, 1)])
        self.assertFalse(source.is_full(saved))

    def test_rows_that_failed_before_go_behind_untried_rows(self):
        tried = [{"name": "공고문.pdf", "ok": False, "warning": "실패", "tries": 1}]
        db = RefillDb([
            db_row("tried-pending", status="pending", views=99, attachment_meta=tried),
            db_row("tried-high", views=90, attachment_meta=tried),
            db_row("fresh-low", views=1),
            db_row("fresh-pending", status="pending"),
        ])
        targets = pipeline.refill_targets(db.program_states(), today=TODAY)
        self.assertEqual([state["id"].split(":")[1] for state in targets],
                         ["fresh-pending", "fresh-low", "tried-pending", "tried-high"])

    def test_dry_run_and_time_budget_write_nothing(self):
        db = self._db()
        with fake_files({"공고문.pdf": long_text(30_000)}):
            report = pipeline.source_refill(db, limit=2, dry_run=True, today=TODAY)
            self.assertEqual(len(report["filled"]), 2)
            self.assertEqual(db.patches, [])
            late = pipeline.source_refill(db, config=enrich.AttachConfig(budget_seconds=-1), today=TODAY)
        self.assertEqual((late["filled"], late["failed"], late["remaining"]), ([], [], 4))
        self.assertEqual(db.patches, [], "시간 예산에 걸린 글은 full 표시 없이 그대로 남는다")

    def test_row_changed_meanwhile_is_left_for_the_next_run(self):
        db = RefillDb([db_row("moved")])
        original = db.programs_by_ids

        def read_then_change(ids):
            rows = original(ids)
            db.rows["cbe_welfare:moved"]["content_hash"] = "h2"
            return rows

        db.programs_by_ids = read_then_change
        with fake_files({"공고문.pdf": long_text(30_000)}):
            report = pipeline.source_refill(db, today=TODAY)
        self.assertEqual((report["filled"], report["remaining"]), ([], 1))

    def test_cli_prints_filled_failed_remaining(self):
        report = {"filled": ["a", "b"], "failed": ["c"], "retry": ["d"], "errors": [], "remaining": 7, "dry_run": False}
        buffer = io.StringIO()
        with (
            mock.patch("edu_data.cli._require_db", return_value=object()),
            mock.patch("edu_data.cli.pipeline.source_refill", return_value=report) as refill,
            contextlib.redirect_stdout(buffer),
        ):
            code = cli.main(["source-refill", "--limit", "3", "--budget", "60"])
        self.assertEqual(code, 0)
        self.assertIn("filled=2 failed=1 remaining=7 retry=1", buffer.getvalue())
        self.assertEqual(refill.call_args.kwargs["limit"], 3)
        self.assertEqual(refill.call_args.kwargs["config"].budget_seconds, 60)
        self.assertFalse(refill.call_args.kwargs["dry_run"])


# ── 5) CLI·Supabase ─────────────────────────────────────────
class CliTest(unittest.TestCase):
    def test_collect_stores_the_full_text(self):
        full = "[지침.pdf]\n" + HEAD + long_text(30_000)

        class Board:
            source = type("Source", (), {"label": "충청북도교육청 노사정책과 맞춤형복지"})()

            def collect(self, **_kwargs):
                return [program(["지침.pdf"], "1001")]

        def fake_enrich(programs, **kwargs):
            self.assertEqual(kwargs["config"].max_files, 12)
            self.assertEqual(kwargs["config"].max_chars, 600_000)
            for item in programs:
                item.attachment_text = full
            return enrich.EnrichStats(tried=1, ok=1)

        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "programs.json"
            with (
                mock.patch("edu_data.cli.adapter", return_value=Board()),
                mock.patch("edu_data.cli.enrich.enrich", side_effect=fake_enrich),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                code = cli.main(["collect", "--force", "--source", "cbe_welfare", "--attachments", "5",
                                 "--state", str(pathlib.Path(tmp) / "state.json"), "--out", str(out)])
            self.assertEqual(code, 0)
            row = json.loads(out.read_text(encoding="utf-8"))[0]
        self.assertEqual(row["attachment_text"], full)
        self.assertEqual(row["attachment_hash"], NormalizedProgram(source="s", source_id="1", name="n", attachment_text=full).attachment_hash())

    def test_store_chars_option_is_gone(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.build_parser().parse_args(["collect", "--store-chars", "2500"])

    def test_ai_export_passes_the_budget(self):
        payload = {"counts": {"exported": 0}, "items": []}
        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch("edu_data.cli._require_db", return_value=object()),
                mock.patch("edu_data.cli.ai_refine.queue", return_value=payload) as queue,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                cli.main(["ai-export", "--limit", "7", "--budget-chars", "120000", "--out", str(pathlib.Path(tmp) / "q.json")])
                self.assertEqual(queue.call_args.kwargs, {"limit": 7, "budget_chars": 120_000})
                cli.main(["ai-export", "--out", str(pathlib.Path(tmp) / "q.json")])
                self.assertEqual(queue.call_args.kwargs, {"limit": 20, "budget_chars": ai_refine.BUDGET_CHARS})
        self.assertEqual((ai_refine.BUDGET_CHARS, ai_refine.INLINE_CHARS, source.PART_CHARS), (300_000, 20_000, 15_000))


class SupabaseSizeTest(unittest.TestCase):
    """전문이 든 행을 크게 묶어 읽지 않는다."""

    class Db(Supabase):
        def __init__(self):
            super().__init__("https://example.supabase.co", "service-key")
            self.calls: list[tuple[str, str]] = []

        def _request(self, method, path, payload=None, *, prefer=None):  # type: ignore[override]
            self.calls.append((method, path))
            return [{"id": "x"}]

    def test_state_select_has_fullness_columns_but_not_the_text(self):
        columns = Supabase.STATE_SELECT.split(",")
        self.assertIn("attachments", columns)
        self.assertIn("attachment_meta", columns)
        self.assertNotIn("attachment_text", columns)
        db = self.Db()
        db.program_states()
        self.assertNotIn("attachment_text", db.calls[0][1])

    def test_full_rows_are_read_five_at_a_time(self):
        db = self.Db()
        db.programs_by_ids([f"s:{index}" for index in range(12)])
        self.assertEqual(len(db.calls), 3)
        self.assertTrue(all(path.count("s%3A") <= 5 for _, path in db.calls))

    def test_patch_does_not_return_the_whole_row(self):
        db = self.Db()
        self.assertTrue(db.patch_program("s:1", {"attachment_text": "전문"}, content_hash="h1"))
        self.assertIn("select=id", db.calls[0][1])

    def test_pending_picks_ids_first(self):
        db = self.Db()
        db.pending(limit=10)
        self.assertNotIn("select=*", db.calls[0][1])
        self.assertNotIn("select=*", db.calls[1][1])
        self.assertIn("select=*", db.calls[2][1], "전체 행은 고른 뒤에 몇 건씩 읽는다")


if __name__ == "__main__":
    unittest.main()
