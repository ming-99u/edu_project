"""오픈웍스 게시판 어댑터 — 목록·상세 HTML 모양을 고정해 둔다 (네트워크 없이)."""

from __future__ import annotations

import unittest

from edu_data.sources import SOURCES, adapter
from edu_data.sources.openworks import OpenworksBoard, OpenworksSource, parse_detail, parse_list

BASE = "https://www.gne.go.kr"

LIST_HTML = """
<table class="bd-list">
  <thead><tr><th>번호</th><th>제목</th><th>등록자명</th><th>등록일시</th><th>조회수</th></tr></thead>
  <tbody>
    <tr>
      <td class="bbs_num text-center">4201</td>
      <td class="bbs_title"><a href="BD_selectBbs.do?q_bbsSn=1464&amp;q_bbsDocNo=20261201135635984"
          onclick="opView('20261201135635984');return false;">2026. 명동유치원 유초이음 전문적학습공동체 연구 결과물</a>
          <img class="bbsFilesImage" src="/resources/openworks4/image/bbs/ico_attach.png" alt="2 개의 첨부파일이 있습니다.">
      </td>
      <td>노사협력과</td>
      <td>2026.12.01</td>
      <td>124</td>
    </tr>
    <tr>
      <td class="bbs_num text-center">4200</td>
      <td class="bbs_title"><a href="BD_selectBbs.do?q_bbsSn=1464&amp;q_bbsDocNo=20260220181522457">2026. 공무원 맞춤형 복지제도 업무 처리기준</a></td>
      <td>노사협력과</td>
      <td>2026.02.20</td>
      <td>3,201</td>
    </tr>
    <tr>
      <td class="bbs_num text-center">4199</td>
      <td class="bbs_title"><a href="BD_selectBbs.do?q_bbsSn=1464&amp;q_bbsDocNo=20260220181641658">2026. 교육공무직원 맞춤형 복지제도 업무 처리기준</a></td>
      <td>노사협력과</td>
      <td>2026.02.20</td>
      <td>1,050</td>
    </tr>
  </tbody>
</table>
"""

DETAIL_HTML = """
<div class="bd-view">
  <h3 class="vtitle"><span class="tit">2026. 공무원 맞춤형 복지제도 업무 처리기준</span></h3>
  <div class="bd-view__vcontent">
    <div class="txt">2026. 공무원 맞춤형 복지제도 업무 처리기준<br /><br />적용 대상: 교육감 소속 공무원<br />신청 기간: 2026. 1. 1. ~ 12. 31.</div>
  </div>
  <div class="bd-view__vattach">
    <span class="tit">첨부파일</span>
    <ul>
      <li><a href="/component/file/ND_fileDownload.do?q_fileSn=181584055&amp;q_fileId=79470d0f" class="file">
        <img src="/resources/openworks4/image/bbs/ico_hwp.png" alt="hwpx 이미지"> 1._2026._공무원_맞춤형_복지제도_업무_처리기준.hwpx</a></li>
      <li><a href="/component/file/ND_fileDownload.do?q_fileSn=1&amp;q_fileId=2" class="file">미리보기.jpg</a></li>
    </ul>
  </div>
</div>
"""


class OpenworksParseTest(unittest.TestCase):
    def test_parse_list(self):
        entries = parse_list(LIST_HTML, BASE)
        self.assertEqual(len(entries), 3)
        self.assertEqual(entries[0].ntt_sn, "20261201135635984")
        self.assertEqual(entries[0].title, "2026. 명동유치원 유초이음 전문적학습공동체 연구 결과물")
        self.assertEqual(entries[0].posted_at, "2026-12-01")
        self.assertEqual(entries[0].views, 124)
        self.assertEqual(entries[1].views, 3201)
        self.assertEqual(entries[1].author, "노사협력과")

    def test_parse_detail(self):
        detail = parse_detail(DETAIL_HTML, BASE)
        self.assertEqual(detail["title"], "2026. 공무원 맞춤형 복지제도 업무 처리기준")
        self.assertIn("적용 대상", detail["body_text"])
        self.assertEqual(len(detail["attachments"]), 1, "이미지 첨부는 제외한다")
        self.assertEqual(detail["attachments"][0]["name"], "1._2026._공무원_맞춤형_복지제도_업무_처리기준.hwpx")
        self.assertTrue(detail["attachments"][0]["url"].startswith("https://www.gne.go.kr/component/file/ND_fileDownload.do"))

    def test_to_program(self):
        source = OpenworksSource(
            code="gne_biz",
            label="경상남도교육청 알림마당 업무자료실",
            base_url=BASE,
            bbs_sn="1464",
            org="경상남도교육청",
            region="경남",
            default_category="맞춤형복지",
        )
        board = OpenworksBoard(source)
        entry = parse_list(LIST_HTML, BASE)[1]
        program = board.to_program(entry, parse_detail(DETAIL_HTML, BASE))
        self.assertEqual(program.id, "gne_biz:20260220181522457")
        self.assertEqual(program.region, "경남")
        self.assertEqual(program.category, "맞춤형복지")
        self.assertIn("selectBbs.do", program.url)
        self.assertEqual(program.posted_at, "2026-02-20")
        self.assertEqual(len(program.attachments), 1)
        self.assertEqual(program.apply_end, "2026-12-31")

    def test_url_shapes(self):
        board = adapter("gne_biz")
        self.assertIn("BD_selectBbsList.do?", board.list_url(1))
        self.assertIn("q_bbsSn=1464", board.list_url(1))
        # 노사협력과 자료실 파라미터 — 이게 빠지면 사이트 기본 게시판이 와서 복지 지침이 0건이 된다
        self.assertIn("q_lwrkCdId=15", board.list_url(1))
        self.assertIn("q_clsfNo=1", board.list_url(1))
        # 2쪽 — 화면이 함께 보내는 파라미터가 있으면 주소로도 쪽을 넘길 수 있다(2026-12-02 실측)
        self.assertIn("q_currPage=2", board.list_url(2))
        self.assertIn("q_bbsSn=1464", board.list_url(2))
        self.assertIn("BD_selectBbs.do?q_bbsSn=1464", board.detail_url("123"))
        self.assertIn("q_bbsDocNo=123", board.detail_url("123"))

    def test_paging_needs_list_params(self):
        """파라미터 없이 만든 주소에 q_currPage 만 붙이면 서버가 '잘못된 URL' 을 준다 — 2쪽은 비운다."""
        plain = OpenworksSource(
            code="x", label="x", base_url=BASE, bbs_sn="9", org="x", region="경남"
        )
        board = OpenworksBoard(plain)
        self.assertIn("q_bbsSn=9", board.list_url(1))
        self.assertEqual(board.list_url(2), "")

    def test_registered_source_uses_openworks_adapter(self):
        self.assertIn("gne_biz", SOURCES)
        self.assertIn("sen_welfare", SOURCES)
        self.assertIsInstance(adapter("sen_welfare"), OpenworksBoard)


if __name__ == "__main__":
    unittest.main()
