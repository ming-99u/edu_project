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

    def test_attachment_only_post_gets_body_and_summary(self):
        """게시판 본문이 "붙임 참고" 한 줄인 글 — 첨부에서 읽은 글자로 본문·요약을 채운다.

        경남·부산 지침 글은 본문이 거의 없고 첨부(hwpx)에 내용이 있다. 예전에는 본문이 빈 글도
        요약이 비어 목록 카드에 아무 설명이 없었다.
        """
        from edu_data import refine  # 순환 import 를 피해 여기서

        attach = (
            "[지침.hwpx]\n"
            "2026년 맞춤형복지제도 운영계획\n"
            "적용 대상\n❍ 교육감 소속 공무원\n"
            "기본복지점수는 1,100점이며 근속 10년까지 100점을 더한다.\n"
        )
        item = program(summary="", attachment_text=attach)
        item.extra = {**item.extra, "body_text": "붙임 참고"}
        guide = refine.build_guide(item.to_dict())
        row = pipeline.program_to_row(item, guide=guide)
        self.assertIn("맞춤형복지제도 운영계획", row["content_html"], "첨부 글자가 본문이 된다")
        self.assertTrue(row["summary"].strip(), "요약이 비지 않는다")

    def test_short_summary_is_kept_when_attachment_missing(self):
        item = program(summary="지침", attachment_text="")
        row = pipeline.program_to_row(item)
        self.assertEqual(row["summary"], "지침")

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


class BalanceTest(unittest.TestCase):
    def test_old_source_survives_the_recency_cut(self):
        """신규 게시판(서울·경남)의 최신 글이 오래됐다고 통째로 0건이 되면 안 된다."""
        programs = [program(source="goe_press", source_id=str(i), posted_at=f"2026-12-0{i + 1}") for i in range(5)]
        programs.append(program(source="sen_welfare", source_id="w1", posted_at="2026-03-24"))
        picked = pipeline.pick_balanced(programs, 3)
        self.assertEqual(len(picked), 3)
        self.assertIn("sen_welfare", [p.source for p in picked], "오래된 지침 글도 소스 대표로 남는다")
        self.assertEqual([p.source for p in picked][0], "goe_press", "화면 순서는 최신순")

    def test_limit_fills_by_recency_after_reserving_one(self):
        programs = [program(source="a", source_id=str(i), posted_at=f"2026-12-0{i + 1}") for i in range(4)]
        programs.append(program(source="b", source_id="b1", posted_at="2025-01-01"))
        picked = pipeline.pick_balanced(programs, 3)
        self.assertEqual(len(picked), 3)
        self.assertEqual(sum(1 for p in picked if p.source == "a"), 2)
        self.assertEqual([p.source for p in picked], ["a", "a", "b"], "최신순 정렬")

    def test_per_source_zero_keeps_old_behaviour(self):
        programs = [program(source="a", source_id=str(i), posted_at=f"2026-12-0{i + 1}") for i in range(3)]
        programs.append(program(source="b", source_id="b1", posted_at="2025-01-01"))
        picked = pipeline.pick_balanced(programs, 2, per_source=0)
        self.assertEqual([p.source for p in picked], ["a", "a"])

    def test_no_limit_returns_everything_newest_first(self):
        programs = [program(source="a", source_id="1", posted_at="2026-01-01"), program(source="b", source_id="2", posted_at="2026-05-05")]
        self.assertEqual([p.source for p in pipeline.pick_balanced(programs, 0)], ["b", "a"])

    def test_per_source_map_reserves_more_for_thin_board(self):
        """제주 총무과처럼 몇 달에 1건씩 올라오는 게시판은 자리를 더 예약한다."""
        programs = [program(source="a", source_id=str(i), posted_at=f"2026-12-0{i + 1}") for i in range(4)]
        programs += [program(source="jje_hr", source_id=f"j{i}", posted_at=f"2025-0{i + 1}-01") for i in range(3)]
        picked = pipeline.pick_balanced(programs, 5, per_source=1, per_source_map={"jje_hr": 3})
        self.assertEqual(sum(1 for p in picked if p.source == "jje_hr"), 3)


class PayloadTest(unittest.TestCase):
    def test_upsert_payload_has_db_keys(self):
        row = pipeline.program_to_row(program())
        payload = pipeline.upsert_payload(row)
        for key in ("id", "slug", "source", "source_id", "name", "region", "status", "content_hash", "attachment_hash"):
            self.assertIn(key, payload)
        self.assertEqual(payload["region"], "충북")

    def test_upsert_payload_carries_apply_period(self):
        """신청기간은 DB 컬럼명(apply_start·apply_end)으로 실려야 한다.

        예전에는 row 에 application_start·application_end 로 넣어, edu_apply_program RPC 의
        payload->>'apply_end' 가 늘 빈 값이었다 — 모든 글의 신청기간이 null 로 저장됐다.
        """
        row = pipeline.program_to_row(
            program(apply_start="2026-11-01", apply_end="2026-11-20")
        )
        payload = pipeline.upsert_payload(row)
        self.assertEqual(payload["apply_start"], "2026-11-01")
        self.assertEqual(payload["apply_end"], "2026-11-20")
        self.assertNotIn("application_end", payload)
        self.assertNotIn("application_start", payload)

    def test_refined_payload_carries_guide_hash(self):
        row = pipeline.program_to_row(program())
        refined = pipeline.refine_items([row])[0]
        payload = pipeline.refined_payload(refined)
        self.assertEqual(payload["guide"]["attachment_hash"], row["attachment_hash"])
        self.assertIn("documents", payload)

    def test_payload_drops_nul_characters(self):
        """HWP·PDF 에서 온 \\x00 이 payload 에 남으면 edu_upsert_program 이 HTTP 400 (22P05) 으로 실패한다.

        2026-12-02 jbe_budget:1030923 실패 원인 — errors=1 로 빨개졌는데 로그에 이유가 없었다
        (PR #11 이 id·단계·예외를 남기게 고쳤고, 그 로그로 이 원인을 찾았다).
        """
        row = pipeline.program_to_row(
            program(name="2026년 맞춤형복지\x00 운영계획", attachment_text="복지점수 1,000점\x00\n근속 10점")
        )
        row["guide"] = {"headline": "기본\x00 점수", "documents": ["서식\x001"]}
        row["extra"] = {"body_text": "본문\x00"}
        payload = pipeline.upsert_payload(row)
        refined = pipeline.refined_payload(row)
        self.assertNotIn("\x00", payload["name"])
        self.assertNotIn("\x00", payload["attachment_text"])
        self.assertNotIn("\x00", payload["content_html"])
        self.assertNotIn("\x00", payload["extra"]["body_text"])
        self.assertNotIn("\x00", refined["guide"]["headline"])
        self.assertNotIn("\x00", refined["guide"]["documents"][0])
        self.assertEqual(payload["name"], "2026년 맞춤형복지 운영계획")
        self.assertIn("\n", payload["attachment_text"], "줄바꿈은 남긴다")


if __name__ == "__main__":
    unittest.main()
