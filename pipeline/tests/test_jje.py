"""제주특별자치도교육청 CMS(/board/*.jje) 목록·상세 파서 (네트워크 없이)."""

from __future__ import annotations

import unittest

from edu_data.sources import SOURCES, adapter
from edu_data.sources.jje import JjeBoard, JjeSource, parse_detail, parse_list

LIST_HTML = """
<tbody>
  <tr>
    <td scope="col">공지</td>
    <td scope="col" class="title"><a href="/board/view.jje?boardId=BBS_0000077&amp;menuCd=DOM_000000115014002000&amp;orderBy=REGISTER_DATE DESC&amp;paging=ok&amp;startPage=1&amp;categoryCode1=K&amp;dataSid=1302090" title="제주특별자치도교육감 소속 지방공무원 장기재직휴가 운영지침">장기재직휴가 운영지침</a></td>
    <td scope="col"><a href="/board/download.jje?boardId=BBS_0000077&amp;dataSid=1302090&amp;fileSid=1400981">파일</a></td>
    <td>2025-01-22</td>
  </tr>
  <tr>
    <td scope="col">148</td>
    <td scope="col" class="title"><a href="/board/view.jje?boardId=BBS_0000077&amp;menuCd=DOM_000000115014002000&amp;paging=ok&amp;dataSid=1475610" title="제18대 제주특별자치도교육감직인수위원회 백서">백서</a></td>
    <td>2026-07-17</td>
  </tr>
</tbody>
"""

DETAIL_HTML = """
<div class="boardViewWrap">
  <p class="bdvTit">제주특별자치도교육감 소속 지방공무원 장기재직휴가 운영지침</p>
  <p class="bdvInfo"><span class="bdName">총무과</span><span class="bdHit">3778회</span><span class="bdDate">2025-01-22</span></p>
  <ul class="bdvFileWrap">
    <li class='bdvFileList'>
      <a href="/board/download.jje?boardId=BBS_0000077&amp;menuCd=DOM_000000115014002000&amp;dataSid=1302090&amp;fileSid=1400981" title="제주특별자치도교육감 소속 지방공무원 장기재직휴가 운영지침.pdf 다운받기" class="bdvfileName">...pdf (384 kb)</a>
    </li>
    <li class='bdvFileList'>
      <a href="/board/SynapViewer.jje?boardId=BBS_0000077&amp;dataSid=1302090" title="바로보기">바로보기</a>
    </li>
  </ul>
  <div class="bdvCntWrap">
    <p>2026년 개정 장기재직휴가 운영지침입니다.</p>
  </div>
</div>
"""


class JjeParseTest(unittest.TestCase):
    def test_parse_list(self):
        entries = parse_list(LIST_HTML)
        self.assertEqual([e.ntt_sn for e in entries], ["1302090", "1475610"])
        self.assertEqual(entries[0].title, "제주특별자치도교육감 소속 지방공무원 장기재직휴가 운영지침")
        self.assertEqual(entries[0].posted_at, "2025-01-22")

    def test_parse_detail(self):
        detail = parse_detail(DETAIL_HTML, "https://www.jje.go.kr")
        self.assertEqual(detail["title"], "제주특별자치도교육감 소속 지방공무원 장기재직휴가 운영지침")
        self.assertIn("장기재직휴가", detail["body_text"])
        self.assertEqual(len(detail["attachments"]), 1)
        self.assertEqual(
            detail["attachments"][0]["url"],
            "https://www.jje.go.kr/board/download.jje?boardId=BBS_0000077&menuCd=DOM_000000115014002000&dataSid=1302090&fileSid=1400981",
        )

    def test_source_registered(self):
        self.assertIn("jje_hr", SOURCES)
        self.assertEqual(SOURCES["jje_hr"].region, "제주")
        self.assertIsInstance(adapter("jje_hr"), JjeBoard)

    def test_title_keywords_filter(self):
        board = JjeBoard(JjeSource(
            code="t",
            label="t",
            base_url="https://www.jje.go.kr",
            board_id="BBS_0000077",
            menu_cd="DOM_000000115014002000",
            org="제주특별자치도교육청",
            region="제주",
            title_keywords=("휴가",),
        ))
        board.entries = lambda page=1: parse_list(LIST_HTML)  # type: ignore[assignment]
        got = board.collect(with_detail=False)
        self.assertEqual([p.source_id for p in got], ["1302090"])
        self.assertTrue(got[0].name.startswith("제주특별자치도교육감"))


if __name__ == "__main__":
    unittest.main()
