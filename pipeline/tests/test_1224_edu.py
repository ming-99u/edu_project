"""2026-12-24 점검 — pen_job:1187309 접수기간 충돌(게시판 본문 vs 게시판 접수기간 필드/첨부 공고문) · 인천 ice_labor www 호스트.

* 게시판 본문 "3. 원서 접수 기간: 2026.12.23.(수)~2027.1.6.(수)" 와
  게시판 접수기간 필드 "2026/12/23 ~ 2027/01/05" 가 다르다 — 필드가 구조화된 값이라 우선하고
  충돌을 extra.date_conflict 에 남긴다.
* 첨부 공고문 "7. 원서 접수 / 가. 기간 : 2026.12.24.(목요일) ~ 2027.1.5.(화요일)까지" 는
  게시판 기간과 1일씩 어긋난다 — 공고문(원문)을 우선한다.
* 첨부에서 멀리 떨어진 다른 일정(수업 기간 2027.3.2.~7.16.)을 잘못 집은 경우는 덮어쓰지 않는다.
* 인천 ice_labor base_url 은 www.ice.go.kr 직접(302 한 홉 제거).
"""

from __future__ import annotations

import datetime as dt
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import pipeline  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402
from edu_data.sources import SOURCES, adapter  # noqa: E402
from edu_data.sources.egov_board import Detail, ListEntry, parse_detail  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
TODAY = dt.date(2026, 12, 24)

# pen.go.kr 1187309 게시판 본문(실측)
BODY_1187309 = (
    "2027학년도 동인고등학교 기간제교사 채용 공고입니다.\n"
    "1. 채용 예정 과목 및 인원: 국어 1명, 공통사회 1명, 미술 1명, 보건 1명 총 4명\n"
    "2. 채용 기간: 2027.03.01.~2028.02.29.\n"
    "3. 원서 접수 기간: 2026.12.23.(수)~2027.1.6.(수)\n"
    "4. 원서 접수 방법: 이메일 접수(공고문 참고) 붙임 2027학년도 동인고등학교 기간제교사 채용 공고문 1부. 끝."
)

# 첨부 공고문(2027학년도 동인고등학교 기간제교사 채용 공고문.hwpx)의 접수 부분(실측)
ATTACHMENT_1187309 = (
    "[2027학년도 동인고등학교 기간제교사 채용 공고문(국어1,공통사회1,미술1,보건1 총 4명).hwpx]\n"
    "학교법인 대성학원 공고 제2026-14호\n"
    "기간제교사 채용 공고\n"
    "3. 채용 기간 : 2027.03.01. ~ 2028.02.29. (1년)\n"
    "7. 원서 접수\n"
    "가. 기간 : 2026.12.24.(목요일) ~ 2027.1.5.(화요일)까지\n"
    "나. 접수처 : rlathfk11@korea.kr (이메일 접수만 허용)\n"
    "다. 문의처: 동인고등학교 행정실(☎070-5175-9511)\n"
)

# 1187301 첨부 — '수업 기간(2027.3.2.~7.16.)' 이 앞 줄의 '모집 분야' 라벨에 끌려 접수 기간으로 읽힌다
ATTACHMENT_1187301_MISMATCH = (
    "[2027학년도 부산개성중학교 자유학기 활동 프로그램 개인위탁 운영자 모집 추가 안내.hwpx]\n"
    "1. 모집 분야 및 인원(1명) - 수업 기간: 2027년 3월 2일(화) ~ 2027년 7월 16일(금) (본교 학사일정에 따라 변동 가능)\n"
    "2. 모집 세부 사항 1) 공고 기간: 2026년 12월 24일(목) ~ 2026년 12월 29일(화)\n"
)


def _program(**kwargs) -> NormalizedProgram:
    base = dict(
        source="pen_job",
        source_id="1187309",
        name="2027학년도 동인고등학교 기간제교사 채용 공고",
        url="https://www.pen.go.kr/main/na/ntt/selectNttInfo.do?mi=30367&bbsId=2364&nttSn=1187309",
        category="기간제·공무직",
        region="부산",
        provider="부산광역시교육청",
        summary="동인고등학교 기간제교사 채용 공고입니다.",
        posted_at="2026-12-23",
        apply_start="2026-12-23",
        apply_end="2027-01-06",
        deadline="2027-01-06",
        attachments=[{"name": "공고문.hwpx", "url": "https://www.pen.go.kr/upload/a.hwpx"}],
        attachment_text=ATTACHMENT_1187309,
    )
    base.update(kwargs)
    return NormalizedProgram(**base)


class ReceiptPeriodFieldTest(unittest.TestCase):
    """게시판이 따로 입력한 '접수기간' 필드를 읽어 본문과 다르면 필드를 우선한다."""

    PAGE = (
        '<div class="bbs_ViewA"><h3>2027학년도 동인고등학교 기간제교사 채용 공고</h3></div>'
        '<ul class="bbsV_data">'
        "<li><strong>작성자</strong>유**</li>"
        "<li><strong>등록일</strong>2026.12.23</li>"
        "<li><strong>조회수</strong>477</li>"
        '<li><strong>접수기간</strong><div class="form">2026/12/23 ~ 2027/01/05</div></li>'
        "</ul>"
        '<div class="bbsV_cont"><p>원서 접수 기간 안내</p></div>'
    )

    def test_parse_detail_reads_receipt_period(self):
        detail = parse_detail(self.PAGE, "https://www.pen.go.kr")
        self.assertEqual(detail.receipt_period, "2026/12/23 ~ 2027/01/05")

    def test_receipt_field_wins_over_body_and_records_conflict(self):
        board = adapter("pen_job")
        entry = ListEntry(ntt_sn="1187309", title="2027학년도 동인고등학교 기간제교사 채용 공고", posted_at="2026-12-23")
        detail = Detail(
            title="2027학년도 동인고등학교 기간제교사 채용 공고",
            posted_at="2026-12-23",
            body_text=BODY_1187309,
            receipt_period="2026/12/23 ~ 2027/01/05",
        )
        program = board.to_program(entry, detail)
        self.assertEqual(program.apply_start, "2026-12-23")
        self.assertEqual(program.apply_end, "2027-01-05", "본문 1.6. 대신 게시판 접수기간 필드 1/5")
        self.assertEqual(program.deadline, "2027-01-05")
        conflict = (program.extra or {}).get("date_conflict") or {}
        self.assertEqual(conflict.get("board_body"), {"start": "2026-12-23", "end": "2027-01-06"})
        self.assertEqual(conflict.get("board_field"), {"start": "2026-12-23", "end": "2027-01-05"})

    def test_same_period_does_not_record_conflict(self):
        board = adapter("pen_job")
        entry = ListEntry(ntt_sn="1187307", title="2027학년도 연천중학교 자유학기제 개인위탁 운영자 채용 공고", posted_at="2026-12-23")
        body = "1. 모집 세부 사항\n가. 접수 기간: 2026.12.23.(수)~12.28.(월) 10:00까지"
        detail = Detail(title=entry.title, posted_at="2026-12-23", body_text=body, receipt_period="2026/12/23 ~ 2026/12/28")
        program = board.to_program(entry, detail)
        self.assertEqual((program.apply_start, program.apply_end), ("2026-12-23", "2026-12-28"))
        self.assertNotIn("date_conflict", program.extra or {})


class AttachmentPeriodPriorityTest(unittest.TestCase):
    """첨부 공고문의 접수 기간이 게시판 기간과 가깝게 어긋나면 공고문을 우선한다."""

    def test_attachment_period_overrides_board_and_records_conflict(self):
        program = _program(
            extra={"date_conflict": {"board_body": {"start": "2026-12-23", "end": "2027-01-06"},
                                     "board_field": {"start": "2026-12-23", "end": "2027-01-05"}}}
        )
        with mock.patch.object(pipeline, "today_kst", return_value=TODAY):
            row = pipeline.program_to_row(program)
        self.assertEqual(row["apply_start"], "2026-12-24")
        self.assertEqual(row["apply_end"], "2027-01-05")
        self.assertEqual(row["deadline"], "2027-01-05")
        conflict = (row.get("extra") or {}).get("date_conflict") or {}
        self.assertEqual(conflict.get("chosen"), "attachment")
        self.assertEqual(conflict.get("attachment"), {"start": "2026-12-24", "end": "2027-01-05"})
        self.assertEqual(conflict.get("board_field", {}).get("end"), "2027-01-05", "게시판 필드 충돌 기록은 남긴다")

    def test_attachment_wrong_distant_period_does_not_override(self):
        """1187301 — 첨부의 '수업 기간(2027.3.2.~7.16.)'을 접수 기간으로 잘못 읽어도, 멀리 떨어진 기간은 덮지 않는다."""
        program = _program(
            source_id="1187301",
            apply_start="2026-12-24",
            apply_end="2026-12-29",
            deadline="2026-12-29",
            attachment_text=ATTACHMENT_1187301_MISMATCH,
        )
        with mock.patch.object(pipeline, "today_kst", return_value=TODAY):
            row = pipeline.program_to_row(program)
        self.assertEqual((row["apply_start"], row["apply_end"], row["deadline"]), ("2026-12-24", "2026-12-29", "2026-12-29"))
        self.assertNotIn("date_conflict", row.get("extra") or {})

    def test_same_period_needs_no_override(self):
        program = _program(apply_start="2026-12-24", apply_end="2027-01-05", deadline="2027-01-05")
        with mock.patch.object(pipeline, "today_kst", return_value=TODAY):
            row = pipeline.program_to_row(program)
        self.assertEqual((row["apply_start"], row["apply_end"]), ("2026-12-24", "2027-01-05"))
        self.assertNotIn("date_conflict", row.get("extra") or {})


class IceHostTest(unittest.TestCase):
    def test_ice_labor_uses_www_host(self):
        self.assertEqual(SOURCES["ice_labor"].base_url, "https://www.ice.go.kr")


class FixSqlRecordTest(unittest.TestCase):
    def test_fix_sql_has_1187309_dates(self):
        sql = (ROOT / "tools" / "fix_1224_edu_1187309.sql").read_text(encoding="utf-8")
        self.assertIn("'pen_job:1187309'", sql)
        self.assertIn("apply_start = '2026-12-24'", sql)
        self.assertIn("apply_end   = '2027-01-05'", sql)
        self.assertIn("deadline    = '2027-01-05'", sql)


if __name__ == "__main__":
    unittest.main()
