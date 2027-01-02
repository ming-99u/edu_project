"""2027-01-02 점검 — 교원모아 수정 4건의 회귀 테스트.

* 인천 ice_labor 차단 응답(77바이트 메타 리프레시) → 홈 워밍업·브라우저형 헤더·1회 재시도
  (2027-01-02 4번째 차단. 사이트를 우회하지 않고 정상 브라우저형 요청만 보완한다).
* 실무 체크포인트 제출서류 상한 8 → 16 (pen_job:1188319 최종합격자 제출서류 7종 복원).
* AI 요약 가드 — 제목 그대로이거나 "붙임과 같이 알려드립니다." 인사말뿐인 요약은 빈 요약으로 보고
  guide 에서 파생한다 (cbe_welfare:1569968·gew_welfare:1200263·cbe_labor:1577436).
"""

from __future__ import annotations

import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import ai_refine, http, normalize, refine, source  # noqa: E402
from edu_data.sources import SOURCES, adapter  # noqa: E402
from edu_data.sources import egov_board  # noqa: E402

META_REFRESH = (
    '<html><head><meta http-equiv="refresh" '
    'content="0;url=https://www.ice.go.kr/law/main.do"></head></html>'
)
LIST_OK = "<html>" + ("x" * 1000) + '<a class="nttInfoBtn" data-id="7">채용 공고</a></html>'


class IceLaborRetryTest(unittest.TestCase):
    def test_blocked_once_then_warmup_and_retry_succeeds(self):
        calls: list[tuple[str, dict]] = []

        def fake_get(url, params=None, **kwargs):
            headers = kwargs.get("headers") or {}
            calls.append((url, headers))
            list_calls = [c for c in calls if "selectNttList.do" in c[0]]
            if "selectNttList.do" in url and len(list_calls) == 1:
                return META_REFRESH
            if url == SOURCES["ice_labor"].base_url:
                return "<html><body>인천광역시교육청</body></html>"
            return LIST_OK

        with mock.patch.object(http, "get_text", fake_get), mock.patch.object(egov_board.time, "sleep") as sleep:
            entries = adapter("ice_labor").entries(1)

        self.assertEqual([e.ntt_sn for e in entries], ["7"])
        self.assertEqual([c[0] for c in calls][1], SOURCES["ice_labor"].base_url, "차단 뒤 홈을 먼저 연다")
        self.assertEqual(len(calls), 3, "목록 → 홈 → 목록 한 번 재시도")
        self.assertEqual(sleep.call_count, 1)
        # 브라우저가 페이지를 열 때 보내는 표준 헤더
        list_headers = calls[0][1]
        self.assertIn("Mozilla", list_headers["User-Agent"])
        self.assertIn("Sec-Fetch-Mode", list_headers)
        self.assertEqual(list_headers["Sec-Fetch-Mode"], "navigate")
        self.assertEqual(list_headers["Sec-Fetch-Dest"], "document")
        self.assertEqual(list_headers["Upgrade-Insecure-Requests"], "1")
        self.assertEqual(calls[1][1]["Sec-Fetch-Site"], "none", "홈 첫 방문은 none")

    def test_still_blocked_after_retry_raises(self):
        calls: list[str] = []

        def fake_get(url, params=None, **kwargs):
            calls.append(url)
            return META_REFRESH

        with mock.patch.object(http, "get_text", fake_get), mock.patch.object(egov_board.time, "sleep"):
            with self.assertRaises(http.BlockedError) as caught:
                adapter("ice_labor").entries(1)
        self.assertIn("메타 리프레시", str(caught.exception))
        self.assertEqual(len(calls), 3)

    def test_other_sources_do_not_retry(self):
        calls: list[str] = []

        def fake_get(url, params=None, **kwargs):
            calls.append(url)
            return META_REFRESH

        with mock.patch.object(http, "get_text", fake_get), mock.patch.object(egov_board.time, "sleep"):
            with self.assertRaises(http.BlockedError):
                adapter("cbe_welfare").entries(1)
        self.assertEqual(len(calls), 1, "브라우저 헤더를 쓰지 않는 소스는 한 번만 부른다")


class PracticeDocsCapTest(unittest.TestCase):
    def test_ai_practice_keeps_fifteen_docs(self):
        raw = {
            "steps": [{"n": 1, "action": "지원서 제출"}],
            "docs": [{"name": f"서류 {i}"} for i in range(15)],
            "confidence": "high",
        }
        practice = refine._normalize_practice(raw)
        self.assertEqual(len(practice["docs"]), 15, "1188319 최종합격자 제출서류까지 남긴다")
        self.assertEqual(practice["docs"][-1]["name"], "서류 14")

    def test_docs_cap_is_sixteen(self):
        raw = {"steps": [{"action": "신청"}], "docs": [{"name": f"서류 {i}"} for i in range(20)], "confidence": "high"}
        practice = refine._normalize_practice(raw)
        self.assertEqual(len(practice["docs"]), refine.PRACTICE_DOCS_MAX)
        self.assertEqual(refine.PRACTICE_DOCS_MAX, 16)


def _ai_row(program_id: str = "cbe_welfare:1", *, name: str = "2026년 맞춤형복지 운영계획", summary: str = "") -> dict:
    return {
        "id": program_id,
        "slug": "cbe-welfare-1",
        "status": "pending",
        "name": name,
        "content_hash": "h1",
        "attachment_hash": "a1",
        "attachment_text": "가" * 800,
        "summary": summary,
        "guide": {
            "headline": "규칙 초안",
            "quick": {"who": "교원", "when": "12월 15일까지"},
            "quality": {"ok": True, "attachment_chars": 800},
        },
    }


class PartialDb:
    def __init__(self, rows: list[dict]):
        self.rows = {row["id"]: row for row in rows}
        self.applied: list[dict] = []

    def programs_by_ids(self, ids):
        return [dict(self.rows[i]) for i in ids if i in self.rows]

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


GOOD_ATTACHMENT_SUMMARY = (
    "충청북도교육청 노사정책과가 마련한 2026년 공무원 맞춤형복지제도 운영계획이다. "
    "기본복지점수 배정, 가족복지점수, 복지점수 청구·정산 절차를 담았다."
)


def _ai_item(program_id: str = "cbe_welfare:1", *, summary: str | None = None, attachment_summary: str = GOOD_ATTACHMENT_SUMMARY) -> dict:
    guide = {
        "headline": "교원 맞춤형복지 점수는 12월 15일까지 청구해요",
        "quick": {"who": "교원", "when": "12월 15일까지"},
        "attachment_summary": attachment_summary,
    }
    receipts = [part["receipt"] for part in source.parts(program_id, "가" * 800)]
    item = {"id": program_id, "content_hash": "h1", "receipts": receipts, "guide": guide}
    if summary is not None:
        item["summary"] = summary
    return item


class SummaryGuardTest(unittest.TestCase):
    def test_title_only_summary_is_replaced_from_guide(self):
        # cbe_welfare:1569968 — 요약이 제목 그대로였다
        db = PartialDb([_ai_row(name="2026년 공무원 맞춤형복지제도 운영계획")])
        item = _ai_item(summary="2026년 공무원 맞춤형복지제도 운영계획")
        report = ai_refine.apply(db, {"items": [item]})
        self.assertEqual(report["published"], ["cbe_welfare:1"], report)
        self.assertEqual(db.rows["cbe_welfare:1"]["summary"], GOOD_ATTACHMENT_SUMMARY)

    def test_attachment_greeting_only_summary_is_replaced_from_guide(self):
        # gew_welfare:1200263 — "맞춤형복지 매뉴얼을 붙임과 같이 알려드립니다."
        db = PartialDb([_ai_row(name="2026년 맞춤형복지 매뉴얼")])
        item = _ai_item(summary="맞춤형복지 매뉴얼을 붙임과 같이 알려드립니다.")
        report = ai_refine.apply(db, {"items": [item]})
        self.assertEqual(report["published"], ["cbe_welfare:1"], report)
        self.assertEqual(db.rows["cbe_welfare:1"]["summary"], GOOD_ATTACHMENT_SUMMARY)

    def test_filler_only_summary_is_replaced_from_guide(self):
        # cbe_labor:1577436 계열 — "붙임과 같이 알려줍니다."만 남은 요약
        db = PartialDb([_ai_row(name="2025. 생활임금위원회 회의결과")])
        item = _ai_item(summary="붙임과 같이 알려줍니다.")
        report = ai_refine.apply(db, {"items": [item]})
        self.assertEqual(report["published"], ["cbe_welfare:1"], report)
        self.assertEqual(db.rows["cbe_welfare:1"]["summary"], GOOD_ATTACHMENT_SUMMARY)

    def test_real_summary_is_kept(self):
        db = PartialDb([_ai_row()])
        item = _ai_item(summary="충북교육청이 2026년 맞춤형복지 운영계획을 안내했다. 복지점수 청구는 12월 15일까지다.")
        report = ai_refine.apply(db, {"items": [item]})
        self.assertEqual(report["published"], ["cbe_welfare:1"], report)
        self.assertEqual(db.rows["cbe_welfare:1"]["summary"], item["summary"])

    def test_tidy_summary_drops_title_and_greeting(self):
        name = "2025. 생활임금위원회 회의결과"
        self.assertEqual(normalize.tidy_summary("2025. 생활임금위원회 회의결과", title=name), "")
        self.assertEqual(normalize.tidy_summary("생활임금위원회 회의 결과를 붙임과 같이 알려줍니다.", title=name), "")
        self.assertEqual(normalize.tidy_summary("붙임과 같이 알려드립니다.", title=name), "")


if __name__ == "__main__":
    unittest.main()
