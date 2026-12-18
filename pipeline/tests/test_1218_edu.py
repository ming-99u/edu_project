"""2026-12-18 점검 — 함정 80자 규칙, 제주 jje_hr URLError 재시도·예외 보완."""

from __future__ import annotations

import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from edu_data import ai_refine, http, quality  # noqa: E402
from edu_data.http import ApiError  # noqa: E402
from edu_data.sources import adapter  # noqa: E402
from edu_data.sources.jje import _alternate_url  # noqa: E402

LIST_HTML = """
<tbody><tr>
  <td class="title"><a href="/board/view.jje?boardId=BBS_0000077&amp;menuCd=DOM_000000115014002000&amp;paging=ok&amp;dataSid=1437000" title="제주특별자치도교육감 소속 지방공무원 유연근무제 운영지침">유연근무제 운영지침</a></td>
  <td>2025-09-04</td>
</tr></tbody>
"""


def guide_with(mistakes: list[str], **quick: str) -> dict:
    return {
        "headline": "제목",
        "doc_type": "notice",
        "quick": {"who": "교직원", "when": "2026.12.1.~12.22.", **quick},
        "mistakes": mistakes,
    }


class PitfallLengthRuleTest(unittest.TestCase):
    """함정 한 항목은 80자 이내 — 넘으면 warnings 에만 남기고 공개는 막지 않는다."""

    def test_long_pitfall_only_warns(self):
        long_one = "대체휴일과 겹치면 마감이 다음 날로 미뤄지지만 실제 마감은 12.23. 12:00이고 서류는 12.24.까지이므로 공고문과 게시판 본문을 함께 확인해야 합니다"
        self.assertGreater(len(long_one), quality.PITFALL_ITEM_RECOMMENDED)
        result = quality.check(guide_with([long_one]), attachment_chars=500)
        self.assertTrue(result["ok"], result["problems"])
        self.assertTrue(any("80자" in w or "권장" in w for w in result["warnings"]), result["warnings"])

    def test_short_pitfall_has_no_warning(self):
        result = quality.check(guide_with(["실제 마감은 12.23. 12:00입니다."]), attachment_chars=500)
        self.assertTrue(result["ok"], result["problems"])
        self.assertEqual(result["warnings"], [])

    def test_spec_and_docs_carry_the_rule(self):
        self.assertIn("80자", ai_refine.SPEC)
        doc = (ROOT.parent / "docs" / "refine-rules.md").read_text(encoding="utf-8")
        self.assertIn("80자", doc)
        schema = (ROOT / "sql" / "001_edu_schema.sql").read_text(encoding="utf-8")
        self.assertIn("함정 문구는 80자 이내", schema)


class JjeRetryTest(unittest.TestCase):
    """제주 jje_hr — 간격을 두고 다시 시도하고, www 유무를 바꾼 주소로도 한 번 더 본다."""

    def test_alternate_url_toggles_www(self):
        self.assertEqual(
            _alternate_url("https://www.jje.go.kr/board/list.jje?a=1"),
            "https://jje.go.kr/board/list.jje?a=1",
        )
        self.assertEqual(
            _alternate_url("https://jje.go.kr/board/list.jje?a=1"),
            "https://www.jje.go.kr/board/list.jje?a=1",
        )
        self.assertEqual(_alternate_url("https://example.com/x"), "")

    def test_falls_back_to_other_host(self):
        board = adapter("jje_hr")
        calls: list[dict] = []

        def fake_get(url, params=None, **kwargs):
            calls.append({"url": url, **kwargs})
            if "www.jje.go.kr" in url:
                raise ApiError("요청이 실패했습니다(URLError — gaierror: temporary failure) — " + url)
            return LIST_HTML

        with mock.patch.object(http, "get_text", fake_get):
            entries = board.entries(1)
        self.assertEqual([e.ntt_sn for e in entries], ["1437000"])
        self.assertEqual(len(calls), 2, "www 주소가 실패하면 www 없는 주소로 한 번 더")
        self.assertEqual(calls[0]["retries"], 3)
        self.assertGreaterEqual(calls[0]["pause"], 2.0)
        self.assertGreaterEqual(calls[0]["timeout"], 45)
        self.assertIn("jje.go.kr", calls[0]["headers"]["Referer"])
        self.assertIn("Mozilla", calls[0]["headers"]["User-Agent"])
        self.assertEqual(calls[0]["headers"]["Connection"], "close")

    def test_both_hosts_failing_raises_with_both_reasons(self):
        board = adapter("jje_hr")

        def fake_get(url, params=None, **kwargs):
            raise ApiError("요청이 실패했습니다(URLError — SSLError: handshake) — " + url)

        with mock.patch.object(http, "get_text", fake_get):
            with self.assertRaises(ApiError) as caught:
                board.entries(1)
        message = str(caught.exception)
        self.assertIn("www.jje.go.kr", message)
        self.assertIn("jje.go.kr", message.replace("www.jje.go.kr", ""))
        self.assertIn("URLError", message)


class HttpErrorReasonTest(unittest.TestCase):
    """URLError 메시지에 원인(reason)을 붙인다 — DNS·TLS·타임아웃을 구분할 수 있게."""

    def test_url_error_includes_reason(self):
        import urllib.error

        def boom(request, timeout=30):
            raise urllib.error.URLError("gaierror: name not known")

        with mock.patch.object(http, "_OPENER", mock.Mock(open=boom)):
            with self.assertRaises(ApiError) as caught:
                http.get_text("https://example.com/x", retries=0)
        self.assertIn("URLError", str(caught.exception))
        self.assertIn("gaierror", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
