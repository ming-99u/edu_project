"""1차 가공 — 분류·날짜·상태 규칙."""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import normalize  # noqa: E402


class ClassifyTest(unittest.TestCase):
    def test_user_type_beat_topic(self):
        # "교육공무직원 맞춤형복지" — 주제보다 대상이 구체적이므로 기간제·공무직
        self.assertEqual(normalize.classify("2026년 교육공무직원 맞춤형복지제도 운영계획"), "기간제·공무직")
        self.assertEqual(normalize.classify("2026년 기간제교원 맞춤형복지제도 운영계획"), "기간제·공무직")

    def test_each_category(self):
        cases = {
            "2026년 공무원 맞춤형복지제도 운영계획": "맞춤형복지",
            "2026년 맞춤형복지 단체보험 청구 안내": "맞춤형복지",
            "교직원 종합건강검진 협력기관 안내": "맞춤형복지",
            "2026학년도 연가·병가 사용 안내": "복무·휴가",
            "육아휴직 신청 절차 안내": "복무·휴가",
            "정근수당 지급 기준 변경 안내": "수당·급여",
            "2026년 성과상여금 지급 계획": "수당·급여",
            "자율연수 휴직 운영 지침": "연수·자격",
            "교직원 학자금 지원 안내": "연수·자격",
            "단체협약 해설 및 이행계획": "기간제·공무직",
            "노무관리매뉴얼 개정 안내": "기간제·공무직",
            "교직원공제회 제휴 숙박시설 안내": "제휴·생활",
            "사학연금 대출 안내": "제휴·생활",
        }
        for title, expected in cases.items():
            self.assertEqual(normalize.classify(title), expected, title)

    def test_body_keywords_and_default(self):
        self.assertEqual(normalize.classify("안내", "복지점수 청구 기간을 확인하세요"), "맞춤형복지")
        self.assertEqual(normalize.classify("알 수 없는 제목", "", default="제휴·생활"), "제휴·생활")
        self.assertEqual(normalize.classify("알 수 없는 제목"), "맞춤형복지")


class DateTest(unittest.TestCase):
    def test_ymd_variants(self):
        self.assertEqual(normalize.ymd("2026.03.31."), "2026-03-31")
        self.assertEqual(normalize.ymd("2026년 3월 5일"), "2026-03-05")
        self.assertEqual(normalize.ymd("2026/12/15"), "2026-12-15")
        self.assertIsNone(normalize.ymd("상시"))
        self.assertIsNone(normalize.ymd("2026.13.40"))

    def test_period_and_deadline(self):
        text = "3. 적용기간: 2026. 1. 1.~12. 31.\n❍ 자율항목 복지점수 청구 마감: 2026. 12. 15."
        self.assertEqual(normalize.parse_period(text), ("2026-01-01", "2026-12-31"))
        self.assertEqual(normalize.parse_deadline(text), "2026-12-15")
        self.assertEqual(normalize.parse_period("기간 없음"), (None, None))

    def test_status(self):
        self.assertEqual(normalize.recruit_status(None, None), "open")
        self.assertEqual(normalize.recruit_status("2026-01-01", "2026-12-31"), "open")
        self.assertEqual(normalize.recruit_status(None, "2020-01-01"), "closed")
        self.assertEqual(normalize.recruit_status("2099-01-01", None), "unknown")


if __name__ == "__main__":
    unittest.main()


class NoticePeriodTest(unittest.TestCase):
    """채용 공고의 접수 기간 — 2026-12-06 부산 학교인력채용 실측 본문.

    한국어 날짜(`2026년 12월 4일(금)`)와 시각(`10:00`), 요일 괄호가 날짜와 구분자 사이에 끼어
    기간을 못 읽었다. 그 글들은 마감일이 없어 `/open`에 오르지 않았다.
    """

    def test_korean_date_with_weekday(self):
        start, end = normalize.parse_period("가. 접수기간: 2026년 12월 4일(금)~ 2026년 12월 9일(수) 15:00시까지")
        self.assertEqual((start, end), ("2026-12-04", "2026-12-09"))

    def test_start_with_time_and_end_without_year(self):
        start, end = normalize.parse_period("가. 원서접수: 2026.12.8.(화) 10:00~ 12.12.(토) 10:00")
        self.assertEqual((start, end), ("2026-12-08", "2026-12-12"))

    def test_until_with_time_is_a_deadline(self):
        self.assertEqual(normalize.parse_deadline("접수기간: 2026. 12. 4.(금) ~ 2026. 12. 10.(목) 15:00까지"), "2026-12-10")
        self.assertEqual(normalize.parse_deadline("2026년 12월 9일(수) 15:00시까지"), "2026-12-09")

    def test_recruitment_label(self):
        self.assertEqual(normalize.parse_period("모집기간: 2026.12.01.~2026.12.20."), ("2026-12-01", "2026-12-20"))
