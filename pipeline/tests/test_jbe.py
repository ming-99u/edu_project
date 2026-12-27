"""전북 CMS(/board/list.jbe) 어댑터 — 목록·상세 HTML 모양을 고정해 둔다 (네트워크 없이)."""

from __future__ import annotations

import unittest

from edu_data.sources import SOURCES, adapter
from edu_data.sources.jbe import JbeBoard, JbeSource, parse_detail, parse_list

BASE = "https://www.jbe.go.kr"


def jbe_source() -> JbeSource:
    """은퇴한 jbe_budget 과 같은 게시판 설정 — 어댑터 단위 테스트용(레지스트리에는 없다)."""
    return JbeSource(
        code="jbe_budget",
        label="전북특별자치도교육청 재무과 부서자료실",
        base_url=BASE,
        board_id="BBS_0000191",
        menu_cd="DOM_000000717003000000",
        org="전북특별자치도교육청",
        region="전북",
    )

LIST_HTML = """
<table class="bbs_list_t">
  <thead><tr><th>번호</th><th>제목</th><th>파일</th><th>작성자</th><th>작성일</th><th>조회</th></tr></thead>
  <tbody>
    <tr>
      <td data-cell-header="번호" >405</td>
      <td data-cell-header="제목 :" class="title"><a href="/board/view.jbe?boardId=BBS_0000191&amp;menuCd=DOM_000000717003000000&amp;orderBy=REGISTER_DATE:DESC&amp;paging=ok&amp;startPage=1&amp;searchOperation=AND&amp;categoryCode1=R&amp;categoryCode2=R_01&amp;dataSid=1211190" title="2026년 하반기 전북특별자치도교육청공무원주택임차임차지원기금운용심의위원회 심의 결과 공개">2026년 하반기 전북특별자치도교육청공무원주택임차임차지원기금운용심의위원회 심의 결과 공개</a></td>
      <td data-cell-header="파일 :"><a href="/board/download.jbe?boardId=BBS_0000191&amp;dataSid=1211190&amp;fileSid=740210"><img src="/images/bbs/icon_file.gif" alt="첨부파일"></a></td>
      <td data-cell-header="작성자 :">재무과</td>
      <td data-cell-header="작성일 :">2026-11-11</td>
      <td data-cell-header="조회 :">133</td>
    </tr>
    <tr>
      <td data-cell-header="번호" >404</td>
      <td data-cell-header="제목 :" class="title"><a href="/board/view.jbe?boardId=BBS_0000191&amp;dataSid=1204565" title="2025년도 맞춤형복지제도 업무처리 세부지침">2025년도 맞춤형복지제도 업무처리 세부지침</a></td>
      <td data-cell-header="파일 :"></td>
      <td data-cell-header="작성자 :">재무과</td>
      <td data-cell-header="작성일 :">2025-02-12</td>
      <td data-cell-header="조회 :">8,093</td>
    </tr>
  </tbody>
</table>
"""

DETAIL_HTML = """
<div class="bbs_skin">
  <div class="bbs_view">
    <div class="bbs_vtop">
      <h4>2025년도 맞춤형복지제도 업무처리 세부지침</h4>
      <ul class="col">
        <li><strong>작성자</strong> : 재무과(장민주)</li>
        <li><strong>작성일</strong> : 2025-02-12</li>
        <li><strong>조회수</strong> : 8093</li>
      </ul>
    </div>
    <div class="bbs_con">
      <p>2025년도 맞춤형복지제도 업무처리 세부지침을 붙임과 같이 안내하오니 업무에 참고해주시기 바랍니다.</p>
    </div>
    <p class="bbs_filedown">
      <a href="/office/board/download.jbe?boardId=BBS_0000191&amp;dataSid=1204565&amp;fileSid=1&amp;token=abc" title="2025년도맞춤형복지제도업무처리세부지침(시행).hwpx" class="ico_file">2025년도맞춤형복지제도업무처리세부지침(시행).hwpx (1128 kb)</a>
      <a href="/office/board/SynapViewer.jbe?boardId=BBS_0000191&amp;fileSid=1" title="뷰어" target="_blank">미리보기</a>
    </p>
  </div>
</div>
"""


class JbeParseTest(unittest.TestCase):
    def test_parse_list(self):
        entries = parse_list(LIST_HTML, BASE)
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0].ntt_sn, "1211190")
        self.assertTrue(entries[0].title.startswith("2026년 하반기"))
        self.assertEqual(entries[0].posted_at, "2026-11-11")
        self.assertEqual(entries[0].author, "재무과")
        self.assertEqual(entries[1].views, 8093)

    def test_parse_detail(self):
        detail = parse_detail(DETAIL_HTML, BASE)
        self.assertEqual(detail["title"], "2025년도 맞춤형복지제도 업무처리 세부지침")
        self.assertIn("붙임과 같이 안내", detail["body_text"])
        self.assertEqual(len(detail["attachments"]), 1, "뷰어 링크는 첨부가 아니다")
        self.assertEqual(detail["attachments"][0]["name"], "2025년도맞춤형복지제도업무처리세부지침(시행).hwpx")
        self.assertTrue(detail["attachments"][0]["url"].startswith("https://www.jbe.go.kr/office/board/download.jbe"))

    def test_to_program(self):
        board = JbeBoard(jbe_source())
        program = board.to_program(parse_list(LIST_HTML, BASE)[1], parse_detail(DETAIL_HTML, BASE))
        self.assertEqual(program.id, "jbe_budget:1204565")
        self.assertEqual(program.region, "전북")
        self.assertEqual(program.posted_at, "2025-02-12")
        self.assertIn("dataSid=1204565", program.url)

    def test_url_shapes(self):
        board = JbeBoard(jbe_source())
        self.assertIn("/office/board/list.jbe?boardId=BBS_0000191", board.list_url(1))
        detail = board.detail_url("1204565")
        self.assertIn("/board/view.jbe?", detail)
        self.assertIn("dataSid=1204565", detail)

    def test_source_retired_from_registry(self):
        """2026-12-27: 전북 재무과(jbe_budget)는 21일 연속 접속 끊김으로 은퇴 — 레지스트리에서 뺐다.

        전북 CMS 어댑터(JbeBoard)는 다른 전북 게시판이 열리면 쓰려고 남긴다.
        """
        self.assertNotIn("jbe_budget", SOURCES)
        with self.assertRaises(KeyError):
            adapter("jbe_budget")
        self.assertEqual(JbeBoard(jbe_source()).source.code, "jbe_budget")

    def test_request_is_retried_with_browser_headers(self):
        """전북교육청이 응답 없이 끊는 동안 — 짧은 타임아웃·재시도·브라우저 헤더로 빨리 포기한다(2026-12-19)."""
        from unittest import mock

        from edu_data import http

        board = JbeBoard(jbe_source())
        seen: dict = {}

        def fake_get(url, params=None, **kwargs):
            seen.update(kwargs)
            seen["url"] = url
            return LIST_HTML

        with mock.patch.object(http, "get_text", fake_get):
            entries = board.entries(1)
        self.assertEqual(len(entries), 2)
        self.assertEqual(seen["retries"], 2, "재시도 2회(총 3번 시도)로 단축 — 13일 연속 실패에도 수집이 멈추지 않는다")
        self.assertEqual(seen["timeout"], 20, "타임아웃 20초로 단축(예전 45초)")
        self.assertGreater(seen["pause"], 0)
        headers = seen["headers"]
        self.assertEqual(headers["Connection"], "close", "끊기는 서버라 연결을 재사용하지 않는다")
        self.assertIn("Mozilla", headers["User-Agent"])
        self.assertIn("jbe.go.kr", headers["Referer"])

    def test_first_page_failure_is_not_silent(self):
        """1쪽 목록이 막히면 0건으로 삼키지 않고 올려보낸다 — 수집 로그에 이유가 남는다(2026-12-06).

        전북 재무과는 사흘 내리 "→ 0건"만 남아 게시판이 빈 것인지 요청이 막힌 것인지 알 수 없었다.
        """
        board = JbeBoard(jbe_source())

        def boom(page: int = 1):
            raise TimeoutError("read timed out")

        board.entries = boom  # type: ignore[method-assign]
        with self.assertRaises(TimeoutError):
            board.collect(pages=1)


if __name__ == "__main__":
    unittest.main()
