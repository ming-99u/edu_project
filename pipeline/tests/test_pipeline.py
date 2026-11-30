"""파이프라인 — 슬러그·멱등 적재·가공 대기열·반영 payload."""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import pipeline  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402


def program(**kwargs) -> NormalizedProgram:
    base = dict(
        source="cbe_welfare",
        source_id="1569968",
        name="2026년 공무원 맞춤형복지제도 운영계획",
        url="https://cutis.cbe.go.kr/dept-23/na/ntt/selectNttInfo.do?nttSn=1569968&mi=11230",
        category="맞춤형복지",
        region="충북",
        provider="충청북도교육청",
        summary="복지점수와 단체보험 기준을 정한 운영계획",
        posted_at="2026-03-31",
        attachments=[{"name": "지침.hwpx", "url": "https://cutis.cbe.go.kr/upload/a.hwpx"}],
        attachment_text="[지침.hwpx]\n적용 대상: 충청북도교육감 소속 공무원",
    )
    base.update(kwargs)
    return NormalizedProgram(**base)


class RowTest(unittest.TestCase):
    def test_slug_and_status(self):
        row = pipeline.program_to_row(program())
        self.assertEqual(row["slug"], "cbe-welfare-1569968")
        self.assertEqual(row["status"], "published")
        self.assertEqual(row["provider_name"], "충청북도교육청")
        self.assertTrue(row["content_html"].startswith("<p>"))

    def test_closed_period_becomes_expired(self):
        row = pipeline.program_to_row(program(apply_end="2020-01-01"))
        self.assertEqual(row["status"], "expired")

    def test_slug_handles_odd_ids(self):
        self.assertEqual(pipeline.slug_for("goe_press", "2383478"), "goe-press-2383478")
        self.assertEqual(pipeline.slug_for("소스", ""), "edu-post")


class QueueTest(unittest.TestCase):
    def test_needs_refine(self):
        row = pipeline.program_to_row(program())
        self.assertTrue(pipeline.needs_refine(row), "guide 가 없으면 가공 대상")
        row["guide"] = {"headline": "요약", "attachment_hash": row["attachment_hash"]}
        self.assertFalse(pipeline.needs_refine(row))
        row["attachment_hash"] = "다른해시"
        self.assertTrue(pipeline.needs_refine(row), "첨부가 바뀌면 다시 가공")

    def test_export_pending_limit_and_skip(self):
        rows = []
        for i in range(5):
            row = pipeline.program_to_row(program(source_id=str(i), views=i))
            rows.append(row)
        rows.append(pipeline.program_to_row(program(source_id="x", status="expired")))
        picked = pipeline.export_pending(rows, limit=3)
        self.assertEqual(len(picked), 3)
        self.assertEqual(picked[0]["views"], 4, "조회 많은 글부터")

    def test_merge_rows_keeps_snapshot_order(self):
        rows = [pipeline.program_to_row(program(source_id=str(i))) for i in range(3)]
        refined = pipeline.refine_items([rows[2]])
        merged, changed = pipeline.merge_rows(rows, refined)
        self.assertEqual(changed, 1)
        self.assertEqual([r["id"] for r in merged], [r["id"] for r in rows])
        self.assertIn("guide", merged[2])


class PayloadTest(unittest.TestCase):
    def test_upsert_payload_has_db_keys(self):
        row = pipeline.program_to_row(program())
        payload = pipeline.upsert_payload(row)
        for key in ("id", "slug", "source", "source_id", "name", "region", "status", "content_hash", "attachment_hash"):
            self.assertIn(key, payload)
        self.assertEqual(payload["region"], "충북")

    def test_refined_payload_carries_guide_hash(self):
        row = pipeline.program_to_row(program())
        refined = pipeline.refine_items([row])[0]
        payload = pipeline.refined_payload(refined)
        self.assertEqual(payload["guide"]["attachment_hash"], row["attachment_hash"])
        self.assertIn("documents", payload)


if __name__ == "__main__":
    unittest.main()
