"""AI 2차 가공 — 새 글은 AI 가 쓴 뒤에만 공개되고, 피클 경로와 MCP 경로가 같은 함수를 탄다."""

from __future__ import annotations

import datetime as dt
import inspect
import unittest
from pathlib import Path

from edu_data import ai_refine, cli, pipeline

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


def _item(program_id: str = "cbe_welfare:1", **guide) -> dict:
    written = {"headline": "교원 맞춤형복지 점수는 12월 15일까지 청구해요", "quick": {"who": "교원", "when": "12월 15일까지"}}
    written.update(guide)
    return {"id": program_id, "content_hash": "h1", "guide": written}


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
                "views": row.get("views", 0),
                "apply_end": row.get("apply_end"),
                "content_hash": row.get("content_hash"),
                "attachment_hash": row.get("attachment_hash"),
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


class PairTest(unittest.TestCase):
    """피클 경로(cli)와 Claude 경로(MCP)는 ai_refine.queue·apply 만 부른다 — 한쪽에만 판단을 넣지 않는다."""

    def test_cli_calls_core(self):
        self.assertIn("ai_refine.queue(", inspect.getsource(cli.cmd_ai_export))
        self.assertIn("ai_refine.apply(", inspect.getsource(cli.cmd_ai_apply))

    def test_mcp_calls_core_and_nothing_else(self):
        source = (SRC / "mcp_server.py").read_text(encoding="utf-8")
        self.assertIn("return ai_refine.queue(_db(), limit=limit)", source)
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


if __name__ == "__main__":
    unittest.main()
