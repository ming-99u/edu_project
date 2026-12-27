"""게시판 HTML 파싱 — 실제 응답(2026-11-30)으로 고정한다.

사이트마다 HTML 이 조금씩 다른데(표/카드, 제목이 링크 안/밖, 첨부 주소 세 가지) 셋 다 읽혀야 한다.
"""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data.sources import SOURCES  # noqa: E402
from edu_data.sources.egov_board import (  # noqa: E402
    BoardSource,
    EgovBoard,
    extract_contact,
    parse_attachments,
    parse_detail,
    parse_list,
)

FIXTURES = pathlib.Path(__file__).parent / "fixtures"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8", errors="replace")


class ListParseTest(unittest.TestCase):
    def test_cbe_table_rows(self):
        entries = parse_list(fixture("cbe_list.html"), "https://cutis.cbe.go.kr")
        self.assertEqual(len(entries), 10)
        first = entries[0]
        self.assertEqual(first.ntt_sn, "1569970")
        self.assertEqual(first.title, "2026년 기간제교원 맞춤형복지제도 운영계획")
        self.assertEqual(first.posted_at, "2026-03-31")

    def test_gew_table_rows(self):
        entries = parse_list(fixture("gew_list.html"), "https://www.gew.kr")
        self.assertEqual(len(entries), 9)
        self.assertEqual(entries[0].ntt_sn, "1200265")
        self.assertEqual(entries[0].posted_at, "2026-04-03")

    def test_goe_card_rows_title_attribute_and_date_inside_link(self):
        entries = parse_list(fixture("goe_list.html"), "https://www.goe.go.kr")
        self.assertEqual(len(entries), 10)
        first = entries[0]
        self.assertEqual(first.ntt_sn, "2383478")
        self.assertEqual(first.title, "학부모의 마음을 듣고, 경기교육의 미래를 함께 그리다")
        self.assertEqual(first.posted_at, "2026-11-30")
        self.assertNotIn("등록일", first.title)


class DetailParseTest(unittest.TestCase):
    def test_cbe_detail_body_meta_attachment(self):
        detail = parse_detail(fixture("cbe_detail.html"), "https://cutis.cbe.go.kr")
        self.assertEqual(detail.title, "2026년 공무원 맞춤형복지제도 운영계획")
        self.assertEqual(detail.author, "노사정책과")
        self.assertEqual(detail.posted_at, "2026-03-31")
        self.assertEqual(detail.body_text, "2026년 공무원 맞춤형복지제도 운영계획")
        self.assertEqual(len(detail.attachments), 1)
        self.assertTrue(detail.attachments[0].url.startswith("https://cutis.cbe.go.kr/upload/"))
        self.assertTrue(detail.attachments[0].name.endswith(".hwpx"))

    def test_gew_detail_previewaxaj_direct_url(self):
        detail = parse_detail(fixture("gew_detail.html"), "https://www.gew.kr")
        self.assertEqual(detail.title, "2026년 맞춤형복지 학교(기관) 담당자 교육자료")
        self.assertTrue(detail.attachments)
        self.assertIn("/upload/gew/", detail.attachments[0].url)

    def test_pen_detail_raonkupload_direct_url_and_filekey_only_fallback(self):
        page = fixture("pen_detail.html")
        detail = parse_detail(page, "https://www.pen.go.kr")
        names = [a.name for a in detail.attachments]
        self.assertTrue(any("업무처리 지침(요약).hwpx" in n for n in names), names)
        self.assertTrue(all(a.url.startswith("https://www.pen.go.kr/upload/") for a in detail.attachments))

    def test_filekey_link_without_direct_url_is_kept(self):
        page = '<a href="/gew/common/nttFileDownload.do?fileKey=abc">2026년 지침.pdf</a>'
        attachments = parse_attachments(page, "https://www.gew.kr")
        self.assertEqual(len(attachments), 1)
        self.assertTrue(attachments[0].url.endswith("fileKey=abc"))

    def test_direct_url_wins_over_filekey_for_same_name(self):
        page = (
            '<a href="/download.do?fileKey=abc">지침.hwpx</a>'
            '<a href="javascript:void(0);" onclick="previewAjax(\'https://x.go.kr/upload/a.hwpx\',\'지침.hwpx\')">미리보기</a>'
        )
        attachments = parse_attachments(page, "https://x.go.kr")
        self.assertEqual(len(attachments), 1)
        self.assertEqual(attachments[0].url, "https://x.go.kr/upload/a.hwpx")


class ProgramMapTest(unittest.TestCase):
    def test_to_program_fields(self):
        source = BoardSource(
            code="cbe_welfare", label="충청북도교육청 노사정책과 맞춤형복지",
            base_url="https://cutis.cbe.go.kr", list_path="/dept-23/na/ntt/selectNttList.do",
            bbs_id="1654", mi="11230", org="충청북도교육청", region="충북",
        )
        board = EgovBoard(source)
        entry = parse_list(fixture("cbe_list.html"), source.base_url)[0]
        detail = parse_detail(fixture("cbe_detail.html"), source.base_url)
        program = board.to_program(entry, detail)
        self.assertEqual(program.source, "cbe_welfare")
        self.assertEqual(program.source_id, "1569970")
        self.assertEqual(program.region, "충북")
        self.assertEqual(program.provider, "충청북도교육청")
        self.assertEqual(program.category, "맞춤형복지")
        self.assertEqual(program.posted_at, "2026-03-31")
        self.assertIn("https://cutis.cbe.go.kr/dept-23/na/ntt/selectNttInfo.do", program.url)
        self.assertEqual(len(program.attachments), 1)
        self.assertEqual(program.status, "open" if not program.apply_end else program.status)

    def test_registered_sources_have_unique_codes_and_paths(self):
        codes = set()
        for source in SOURCES.values():
            self.assertNotIn(source.code, codes)
            codes.add(source.code)
            # CMS 가 다르면 목록 주소도 다르다 — 전자정부/오픈웍스/전북 CMS/제주 CMS 중 하나
            self.assertTrue(
                source.list_path.endswith("selectNttList.do")
                or source.list_path.endswith("BD_selectBbsList.do")
                or source.list_path.endswith("list.jbe")
                or source.list_path.endswith("list.jje"),
                source.list_path,
            )
            self.assertIn(source.region, {"전국", "서울", "경기", "인천", "부산", "대구", "광주", "대전",
                                          "울산", "세종", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주"})
        self.assertGreaterEqual(len(codes), 4, "실제 검증한 소스가 4개 이상이어야 한다")
        # 2026-12-02 추가한 교육청 — 경남·서울은 어댑터가 다르다
        self.assertIn("gne_biz", codes)
        self.assertIn("sen_welfare", codes)
        # 2026-12-27: 전북 재무과(jbe_budget)는 21일 연속 접속 끊김으로 은퇴 — 레지스트리에 없어야 한다
        self.assertNotIn("jbe_budget", codes)
        # 2026-12-04 추가 — 제주 총무과 자료실(복무·휴가 지침 5건)
        self.assertIn("jje_hr", codes)


class ContactExtractTest(unittest.TestCase):
    """문의처 — 문장 끝 "하시기 바랍니다."를 문의처로 잡지 않는다 (2026-12-21)."""

    def test_prose_after_munui_is_skipped(self):
        text = (
            "기타 자세한 사항은 첨부파일을 참고하시기 바라며,\n"
            "동성초등학교 행정실(☎ 051-803-8987, 내선 902)로 문의하시기 바랍니다."
        )
        self.assertEqual(extract_contact(text), "")
        self.assertEqual(extract_contact("문의 주시기 바랍니다."), "")
        self.assertEqual(extract_contact("담당자 교육자료를 입니다."), "")

    def test_real_contact_is_kept(self):
        self.assertEqual(
            extract_contact("문의처: ☎(콜센터) 1588-5114, (보상상담) 1600-0566"),
            "☎(콜센터) 1588-5114, (보상상담) 1600-0566",
        )
        self.assertEqual(extract_contact("문의: 노사정책과 043-290-2203"), "노사정책과 043-290-2203")
        self.assertEqual(extract_contact("문의처: 노사정책과"), "노사정책과")
        self.assertEqual(extract_contact("담당자 이메일: help@edu.go.kr"), "이메일: help@edu.go.kr")

    def test_next_match_is_used_after_prose(self):
        text = "문의하시기 바랍니다.\n문의처: 노사정책과 043-290-2203"
        self.assertEqual(extract_contact(text), "노사정책과 043-290-2203")


if __name__ == "__main__":
    unittest.main()
