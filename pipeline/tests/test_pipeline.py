"""파이프라인 — 슬러그·멱등 적재·가공 대기열·반영 payload."""

from __future__ import annotations

import datetime as dt
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import pipeline, refine  # noqa: E402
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
        self.assertIn("교육감 소속 공무원", row["content_html"], "첨부 글자가 본문이 된다")
        self.assertIn("1,100점", row["content_html"])
        self.assertNotIn("[지침.hwpx]", row["content_html"], "파일명 머리는 본문에 남지 않는다")
        self.assertTrue(row["summary"].strip(), "요약이 비지 않는다")

    def test_always_open_phrase_fills_deadline(self):
        """날짜 없이 '상시 접수·매월 1~15일'만 적힌 글 — 마감 칸을 비워 두면 /open 이 '기간 확인'으로 민다.

        2026-12-11: 전북 공무원 주택임차비(상시 접수·매월 1~15일 신청)처럼 날짜가 없는 글이
        '기간 확인'으로 몰려 어제 /open 상시가 0건이 됐다.
        """
        item = program(name="2026년도 공무원 주택임차비 지원 계획", summary="", posted_at="2026-06-10")
        guide = {"quick": {"when": "상시 접수·지원 · 지원기간 2년(2년 범위 내 1회 연장, 최장 4년)"}}
        row = pipeline.program_to_row(item, guide=guide)
        self.assertEqual(row["deadline"], "상시 접수·지원")
        self.assertIsNone(row["apply_end"])

    def test_date_period_is_not_overwritten(self):
        """날짜가 있는 글은 그대로 — 상시 문구를 덮어쓰지 않는다."""
        item = program(name="기간제 교원 채용", posted_at="2026-12-09", apply_start="2026-12-09", apply_end="2026-12-15")
        guide = {"quick": {"when": "상시 접수"}}
        row = pipeline.program_to_row(item, guide=guide)
        self.assertEqual(row["apply_end"], "2026-12-15")
        self.assertTrue(not row["deadline"] or row["deadline"].startswith("2026-12-15"))

    def test_short_summary_is_kept_when_attachment_missing(self):
        item = program(summary="지침", attachment_text="")
        row = pipeline.program_to_row(item)
        self.assertEqual(row["summary"], "지침")

    def test_title_echo_summary_falls_back_to_attachment(self):
        """제목을 되풀이하고 '공고문 참조'만 붙은 요약 — 첨부에서 쓺 요약으로 대신한다(2026-12-12).

        부산 학교인력채용 채용 글은 본문이 제목 + "※ 기타 자세한 사항은 공고문을 참조바랍니다." 뿐이라
        카드 리드가 같은 말을 두 번 하고 끝났다.
        """
        item = program(
            name="2027학년도 대명여자고등학교 기간제교사 및 시간강사 채용",
            summary=(
                "2027학년도 대명여자고등학교 기간제교사 및 시간강사 채용 공고 "
                "※ 기타 자세한 사항은 공고문을 참조바랍니다."
            ),
            posted_at="2026-12-11",
            category="기간제·공무직",
        )
        guide = {
            "attachment_summary": (
                "대명여자고등학교가 2027학년도 기간제교사 10명과 시간강사 2명을 채용한다. "
                "원서는 12월 17일 13시까지 교무실로 낸다."
            )
        }
        row = pipeline.program_to_row(item, guide=guide)
        self.assertTrue(row["summary"].startswith("대명여자고등학교가"), row["summary"])
        self.assertNotIn("참조바랍니다", row["summary"])

    def test_title_echo_without_attachment_leaves_summary_empty(self):
        """버린 뒤 채울 것이 없으면 빈 문자열 — 카드가 지원대상으로 대신한다(같은 말을 두 번 보이지 않는다)."""
        item = program(
            name="2027학년도 대명여자고등학교 기간제교사 및 시간강사 채용",
            summary=(
                "2027학년도 대명여자고등학교 기간제교사 및 시간강사 채용 공고 "
                "※ 기타 자세한 사항은 공고문을 참조바랍니다."
            ),
            attachment_text="",
            posted_at="2026-12-11",
        )
        row = pipeline.program_to_row(item)
        self.assertEqual(row["summary"], "")

    def test_slug_handles_odd_ids(self):
        self.assertEqual(pipeline.slug_for("goe_press", "2383478"), "goe-press-2383478")
        self.assertEqual(pipeline.slug_for("소스", ""), "edu-post")


class QueueTest(unittest.TestCase):
    def test_needs_refine(self):
        row = pipeline.program_to_row(program())
        self.assertTrue(pipeline.needs_refine(row), "guide 가 없으면 가공 대상")
        row["guide"] = {
            "version": refine.GUIDE_VERSION,
            "headline": "요약",
            "attachment_hash": row["attachment_hash"],
        }
        self.assertFalse(pipeline.needs_refine(row))
        row["guide"] = {**row["guide"], "version": 1}
        self.assertTrue(pipeline.needs_refine(row), "가공 규칙(버전)이 바뀌면 다시 가공")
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


class FilterClosedTest(unittest.TestCase):
    """수집 직후 — 이미 신청이 끝난 글을 빼서 첨부·자리를 쓰지 않게(2026-12-04)."""

    def setUp(self) -> None:
        self.today = dt.date(2026, 12, 4)

    def test_end_date_rules(self):
        self.assertTrue(pipeline.is_expired_end("2026-12-03", today=self.today))
        self.assertFalse(pipeline.is_expired_end("2026-12-04", today=self.today), "마감일 당일은 접수 중")
        for value in (None, "", "  ", "상시모집", "2026년 하반기"):
            self.assertFalse(pipeline.is_expired_end(value, today=self.today), str(value))

    def test_deadline_text_is_the_second_check(self):
        """apply_end 가 비어도 마감 문구에 날짜가 있으면 마감으로 본다(2026-12-07)."""
        self.assertTrue(pipeline.is_expired_end(None, "2026-11-02 ~ 2026-11-22", today=self.today))
        self.assertFalse(pipeline.is_expired_end(None, "2026-12-02 ~ 2026-12-20", today=self.today))
        self.assertFalse(pipeline.is_expired_end(None, "상시모집", today=self.today))
        # apply_end 가 있으면 그 값이 우선한다
        self.assertTrue(pipeline.is_expired_end("2026-12-03", "2026-12-31", today=self.today))

    def test_filter_closed_keeps_open_and_unknown(self):
        programs = [
            program(source_id="closed", apply_end="2026-12-03"),
            program(source_id="today", apply_end="2026-12-04"),
            program(source_id="open", apply_end="2026-12-31"),
            program(source_id="unknown", apply_end=None),
        ]
        alive, closed = pipeline.filter_closed(programs, today=self.today)
        self.assertEqual(closed, 1)
        self.assertEqual([p.source_id for p in alive], ["today", "open", "unknown"])

    def test_collect_today_is_kst_date(self):
        self.assertIsInstance(pipeline.today_kst(), dt.date)


class ExpireSweepTest(unittest.TestCase):
    """기존 글의 마감 갱신 — DB 에서 지난 글을 status='expired' 로 내린다(지우지 않음)."""

    def test_passes_kst_today_and_returns_count(self):
        class FakeDb:
            def __init__(self):
                self.today = None
                self.dry_run = None

            def expire_programs(self, today, *, dry_run=False):
                self.today, self.dry_run = today, dry_run
                return 5

        db = FakeDb()
        self.assertEqual(pipeline.expire_programs(db, today=dt.date(2026, 12, 4)), 5)
        self.assertEqual(db.today, "2026-12-04")
        self.assertFalse(db.dry_run)

    def test_supabase_patch_shape(self):
        """apply_end 가 지난 글과 deadline 만 지난 글을 둘 다 내린다 (2026-12-20)."""
        from edu_data.supabase import Supabase

        calls: list[tuple[str, str, dict, str | None]] = []

        class Fake(Supabase):
            def __init__(self) -> None:
                super().__init__("https://example.supabase.co", "service-key")

            def _request(self, method, path, payload=None, *, prefer=None):  # type: ignore[override]
                calls.append((method, path, payload or {}, prefer))
                if method == "GET":
                    if "deadline=not.is.null" in path:
                        return [
                            {"id": "cbe-welfare-old", "deadline": "2026-12-01"},
                            {"id": "cbe-welfare-always", "deadline": "상시"},
                        ]
                    return [{"id": "cbe-welfare-1"}]
                return None

        self.assertEqual(Fake().expire_programs("2026-12-04"), 2, "apply_end 1건 + deadline 만 지난 1건")
        self.assertEqual(calls[0][0], "GET")
        self.assertIn("apply_end=lt.2026-12-04", calls[0][1])
        self.assertIn("status=eq.published", calls[0][1], "초안은 건드리지 않는다")
        self.assertIn("order=id", calls[0][1])
        self.assertEqual(calls[1][0], "GET")
        self.assertIn("apply_end=is.null", calls[1][1], "apply_end 가 비고 deadline 만 있는 행도 본다")
        self.assertIn("deadline=not.is.null", calls[1][1])
        method, path, payload, prefer = calls[2]
        self.assertEqual(method, "PATCH")
        self.assertIn("edu_programs?", path)
        self.assertEqual(payload["status"], "expired")
        self.assertEqual(prefer, "return=minimal")
        # deadline 만 지난 행은 id 로 내린다 — "상시" 같은 문구 행은 건드리지 않는다
        self.assertEqual(calls[3][0], "PATCH")
        self.assertIn("id=in.(cbe-welfare-old)", calls[3][1])
        self.assertNotIn("cbe-welfare-always", calls[3][1])
        self.assertEqual(calls[3][2]["status"], "expired")
        before = len(calls)
        self.assertEqual(Fake().expire_programs("2026-12-04", dry_run=True), 2, "드라이런이면 PATCH 를 안 보낸다")
        self.assertEqual([c[0] for c in calls[before:]], ["GET", "GET"])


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


class CategorySyncTest(unittest.TestCase):
    """분류 규칙을 고쳤을 때 이미 들어간 글의 분야도 따라 바뀐다 (2026-12-09).

    edu_upsert_program 은 본문 지문이 같으면 category 를 건드리지 않는다 —
    금성고 기간제교사·시설관리실무사 두 건이 옛 분야에 그대로 남았다.
    """

    class FakeDb:
        def __init__(self, state: dict | None):
            self.state = state
            self.patches: list[tuple[str, dict, str]] = []
            self.upserts: list[dict] = []

        def program_states(self, ids):  # noqa: ANN001 - 테스트 대역
            return [self.state] if self.state else []

        def upsert_program(self, payload):
            self.upserts.append(payload)
            return "unchanged"

        def apply_refined(self, payload):
            return "applied"

        def patch_program(self, program_id, fields, *, content_hash):  # noqa: ANN001
            self.patches.append((program_id, fields, content_hash))
            return True

    def test_changed_category_is_patched(self):
        row = pipeline.program_to_row(program())
        row["guide"] = {"headline": "해설", "quality": {"attachment_chars": 500}}
        row["category"] = "기간제·공무직"
        db = self.FakeDb(
            {"id": row["id"], "status": "published", "category": "제휴·생활", "content_hash": row["content_hash"]}
        )
        with mock.patch.object(pipeline.quality, "publishable", lambda guide: True):
            pipeline.apply_refined([row], db)  # type: ignore[arg-type]
        self.assertEqual(len(db.patches), 1, "분야가 다른 글은 그 칸만 정정한다")
        self.assertEqual(db.patches[0][1], {"category": "기간제·공무직"})

    def test_same_category_is_not_patched(self):
        row = pipeline.program_to_row(program())
        row["guide"] = {"headline": "해설", "quality": {"attachment_chars": 500}}
        db = self.FakeDb(
            {"id": row["id"], "status": "published", "category": row["category"], "content_hash": row["content_hash"]}
        )
        with mock.patch.object(pipeline.quality, "publishable", lambda guide: True):
            pipeline.apply_refined([row], db)  # type: ignore[arg-type]
        self.assertEqual(db.patches, [])


if __name__ == "__main__":
    unittest.main()


class BodyTextColumnTest(unittest.TestCase):
    """본문형 공고의 게시판 본문 — DB 칸(005 초안)이 생기면 payload 에 실린다 (2026-12-14)."""

    def test_body_text_is_in_payload(self):
        body = "1. 채용분야: 시간강사\n2. 접수기간: 2026-12-14 ~ 2026-12-16\n3. 제출서류: 응시원서"
        row = pipeline.program_to_row(
            program(name="2027학년도 ○○초 시간강사 채용", attachment_text="", extra={"body_text": body})
        )
        self.assertEqual(row.get("body_text"), body)

    def test_row_to_program_reads_body_text_column(self):
        # 칸이 생긴 뒤 DB 에서 읽은 행 → extra.body_text 로 올려 AI 대기열이 쓴다
        prog = pipeline.row_to_program({"source": "pen_job", "source_id": "1", "name": "글", "body_text": "본문 네 줄"})
        self.assertEqual(prog.extra.get("body_text"), "본문 네 줄")
