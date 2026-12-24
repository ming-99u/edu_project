"""1차 가공 — 분류·날짜·상태 규칙."""

from __future__ import annotations

import datetime as dt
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

    def test_material_titles_follow_topic_before_audience(self):
        # 2026-12-22: ice_labor 자료형 3건이 대상 이름(교육공무직원)에 밀려 기간제·공무직으로 갔다
        self.assertEqual(
            normalize.classify("2026년도 교육공무직원(특수운영직군 포함) 특별휴가(장기재직휴가) 운영 방안 변경"),
            "복무·휴가",
        )
        self.assertEqual(
            normalize.classify("2026. 노동절 등 교육공무직원(특수운영직군 포함) 복무 및 보수"),
            "복무·휴가",
        )
        self.assertEqual(
            normalize.classify("인천광역시교육청-인천광역시교원단체총연합회 2025년 교섭.협의 합의서(2026.3.11.)"),
            "연수·자격",
        )
        # 채용·모집 글은 주제 낱말이 있어도 대상 분류(기간제·공무직)를 그대로 본다
        self.assertEqual(normalize.classify("2027학년도 기간제교원 채용 공고(병가 대체)"), "기간제·공무직")
        # 기존 맞춤형복지 대상 분류는 그대로
        self.assertEqual(normalize.classify("2026년 교육공무직원 맞춤형복지제도 운영계획"), "기간제·공무직")
        self.assertEqual(normalize.classify("2026년 기간제교원 맞춤형복지제도 운영계획"), "기간제·공무직")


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
        # 기준일을 고정한다 — 오늘 날짜로 돌리면 2026-12-31 이 7일 안 마감(soon)으로 바뀐다(2026-12-24)
        today = dt.date(2026, 12, 1)
        self.assertEqual(normalize.recruit_status(None, None), "open")
        self.assertEqual(normalize.recruit_status("2026-01-01", "2026-12-31", today=today), "open")
        self.assertEqual(normalize.recruit_status(None, "2020-01-01", today=today), "closed")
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


class BusanRecruitPeriodTest(unittest.TestCase):
    """2026-12-09 점검 — 부산 학교인력채용 공고문의 기간 표기 세 꼴.

    금성고 기간제교사 글이 "상시 신청 가능"으로 남아 /open·D-day·JobPosting 에서 빠졌고,
    부일전자디자인고 글은 시작일(12.4.)이 마감처럼 보였다.
    """

    def test_dash_between_label_and_range(self):
        text = "1. 원서 접수 기간 - 2026.12.8.(화) ~ 2026.12.11.(금) 13시 2. 채용 인원"
        self.assertEqual(normalize.parse_period(text), ("2026-12-08", "2026-12-11"))

    def test_list_marker_and_label_only(self):
        self.assertEqual(normalize.parse_period("가. 기간 : 2026. 12. 1. ~ 12. 15."), ("2026-12-01", "2026-12-15"))

    def test_hiring_notice_label(self):
        text = (
            "2. 채용기간: 2027년 1월 1일 부터 정년퇴직시까지 "
            "3. 채용공고: 2026. 12. 4.(금) ~ 12.10.(목) 16:00까지 4. 면접일: 2026. 12. 17.(목)"
        )
        # 계약기간(2027~)이 아니라 접수 구간을 잡아야 한다
        self.assertEqual(normalize.parse_period(text), ("2026-12-04", "2026-12-10"))
        self.assertEqual(normalize.parse_deadline(text), "2026-12-10")

    def test_business_period_is_not_application_period(self):
        self.assertEqual(normalize.parse_period("사업기간: 2026. 1. 1. ~ 12. 31. (추진일정)"), (None, None))

    def test_apply_label_beats_term_label_in_same_body(self):
        """2026-12-15 pen_job:1186413 — 계약(근무)기간이 먼저 나와도 접수기간이 신청 기간이다."""
        text = (
            "가. 계약(근무)기간: 2027. 3. 2. ~ 2027. 12. 30.(계약직, 단시간 근로자) "
            "나. 접수기간: 2026. 12. 14.(월) ~ 2026. 12. 18.(금) 10:00"
        )
        self.assertEqual(normalize.parse_period(text), ("2026-12-14", "2026-12-18"))

    def test_apply_label_on_next_line_of_table(self):
        # 라벨과 날짜가 표에서 줄을 나눠 적힌 글
        text = "근무기간\n2027. 3. 1. ~ 2028. 2. 29.\n접수기간\n2026. 12. 10. ~ 12. 18. 18:00"
        self.assertEqual(normalize.parse_period(text, posted_at="2026-12-15"), ("2026-12-10", "2026-12-18"))

    def test_appointment_period_is_not_application_period(self):
        # 임용기간(2027~)이 앞에 있어도 서류접수가 신청 기간이다
        text = "1. 임용기간: 2027. 3. 1. ~ 2028. 2. 29. 2. 서류접수: 2026. 12. 11. ~ 12. 16."
        self.assertEqual(normalize.parse_period(text), ("2026-12-11", "2026-12-16"))


class AmendedNoticeTest(unittest.TestCase):
    """정정 공고 — '변경 전'과 '변경 후'가 함께 있으면 변경 후가 지금 기준 (2026-12-10 부산알로이시오초)."""

    BODY = (
        "2026년12월2일 시행 학교법인소년의집학원 공고 제2026-22호에 변동사항이 있어 아래와 같이 변경하여 시행하고자 합니다. "
        "*변경사항: 응시원서 접수 및 채용 일정 "
        "1.변경 전 가. 응시원서 접수 : 2026.12.21.(월)~ 12.22.(화) 16:00 나. 1차 합격자 발표 : 2026.12.23.(수) 13:00 "
        "2.변경 후 가.응시원서접수 : 2026.12.21.(월)~ 12.23.(수) 16:00 나.1차 합격자 발표 : 2026.12.24.(목) 13:00 "
        "*기타 자세한 사항은 첨부파일 참고해주시기 바랍니다."
    )

    def test_after_section_wins(self):
        self.assertEqual(normalize.parse_period(self.BODY, posted_at="2026-12-09"), ("2026-12-21", "2026-12-23"))
        self.assertNotEqual(normalize.parse_deadline(self.BODY, posted_at="2026-12-09"), "2026-12-22")

    def test_plain_notice_keeps_first_period(self):
        text = "1. 원서 접수 기간 - 2026.12.8.(화) ~ 2026.12.11.(금) 13시 2. 채용 인원"
        self.assertEqual(normalize.parse_period(text, posted_at="2026-12-09"), ("2026-12-08", "2026-12-11"))


class YearlessTablePeriodTest(unittest.TestCase):
    """표 행에 해가 없는 기간 — 게시일의 해를 물려받고, 해를 모르면 날짜를 만들지 않는다.

    2026-12-10 유아놀이상담사 모집 글: 표 행 `1차 서류심사 | 접수기간 | 12. 9.(수) ~ 12. 15.(화) 17:00`
    을 못 읽어 `/open` 에 '상시 신청 가능' 으로 나오고 D-day·JobPosting 에서 빠졌다.
    """

    BODY = (
        "2027년도 교육가족상담실 유아놀이상담사 모집 공고 2026년 12월 9일 "
        "3. 활동 조건 가. 계약 기간: 2027. 1. 1. ~ 2027. 12. 31. (1년) 나. 상담 대상: 부산시내 3~5세 유아 및 보호자 "
        "4. 모집 일정 및 접수처 구분 | 일정 | 비고 1차 서류심사 | 접수기간 | 12. 9.(수) ~ 12. 15.(화) 17:00 "
        "합격자 발표 | 12. 16.(수) 15:00 | 합격자 개별 통지"
    )

    def test_year_from_posted_at(self):
        self.assertEqual(normalize.parse_period(self.BODY, posted_at="2026-12-09"), ("2026-12-09", "2026-12-15"))

    def test_year_from_document_date(self):
        # 게시일을 안 넘겨도 문서에 적힌 "2026년 12월 9일"을 물려받는다
        self.assertEqual(normalize.parse_period(self.BODY), ("2026-12-09", "2026-12-15"))

    def test_no_year_hint_leaves_it_unknown(self):
        # 해를 어디서도 못 찾으면 추정하지 않는다 — 화면은 '기간 확인'
        self.assertEqual(
            normalize.parse_period("1차 서류심사 | 접수기간 | 12. 9.(수) ~ 12. 15.(화) 17:00"),
            (None, None),
        )

    def test_application_period_beats_contract_period(self):
        # 계약 기간(2027~)이 앞에 있어도 접수기간 라벨이 붙은 구간이 신청 기간이다
        start, _end = normalize.parse_period(self.BODY, posted_at="2026-12-09")
        self.assertEqual(start, "2026-12-09")

    def test_range_across_new_year(self):
        self.assertEqual(
            normalize.parse_period("접수기간: 12. 30. ~ 1. 5.", posted_at="2026-12-28"),
            ("2026-12-30", "2027-01-05"),
        )
        # 해가 끝에만 적힌 꿴 — 시작은 전 해다
        self.assertEqual(
            normalize.parse_period("접수기간: 12. 30. ~ 2027. 1. 5.", posted_at="2026-12-28"),
            ("2026-12-30", "2027-01-05"),
        )


class RecruitCategoryTest(unittest.TestCase):
    """채용 공고 분류 — 2026-12-09 라이브 두 건."""

    def test_teacher_recruit_is_contract_category(self):
        title = "2027학년도 금성고등학교 기간제교사 채용 공고(국어, 수학, 영어, 일반사회, 물리, 화학, 전문상담)"
        body = "원서 접수 기간 자격: 해당 과목 중등 2급 이상 정교사 자격증 소지자, 전문상담"
        self.assertEqual(normalize.classify(title, body, default="제휴·생활"), "기간제·공무직")

    def test_site_manager_recruit_is_contract_category(self):
        title = "2027년 북부교육지원청 시설관리실무사 채용"
        body = "시설관리실무사(기간제) 채용. 응시자격: 연령 제한 없음, 자격증"
        self.assertEqual(normalize.classify(title, body, default="맞춤형복지"), "기간제·공무직")

    def test_play_counselor_recruit_is_contract_category(self):
        # 2026-12-10: 본문에 '상담'이 많아 제휴·생활로 공개됐다 — 채용 게시판의 "○○사 모집"은 채용 허브로
        title = "2027년도 교육가족상담실 유아놀이상담사 모집 공고"
        body = "모래놀이상담·언어놀이상담·미술놀이상담 상담사 모집. 보호자 상담 및 양육상담"
        self.assertEqual(normalize.classify(title, body, default="기간제·공무직"), "기간제·공무직")
        # 채용 게시판이 아니면 이 고정 규칙은 걸리지 않는다
        self.assertNotEqual(normalize.classify(title, body, default="맞춤형복지"), "기간제·공무직")


class SummaryCutTest(unittest.TestCase):
    """목록 카드 요약이 날짜·토막에서 끊기지 않게 (2026-12-10 `/latest` 맨 위 두 건)."""

    def test_no_cut_inside_a_date(self):
        text = (
            "2027학년도 동래초등학교에서 근무할 시간강사(영어) 채용 계획을 다음과 같이 공고합니다.\n"
            "1. 접수 기간: 2026. 12. 9.(수) ~ 12. 11.(금) 18:00"
        )
        lines = normalize.split_sentences(text, limit=2)
        self.assertEqual(lines[0], "2027학년도 동래초등학교에서 근무할 시간강사(영어) 채용 계획을 다음과 같이 공고합니다.")
        for line in lines:
            self.assertFalse(line.endswith(("2026.", "12.")), line)

    def test_numbered_fragment_is_not_a_sentence(self):
        text = (
            "2027년 부산한솔학교 운전원(공무원결원대체) 채용 공고\n"
            "1. 채용인원: 4명\n2. 계약기간: 2027. 1. 1. ~ 2027. 12. 31.(1년, 기간제)"
        )
        lines = normalize.split_sentences(text, limit=2)
        self.assertEqual(lines[0], "2027년 부산한솔학교 운전원(공무원결원대체) 채용 공고")
        self.assertFalse(any(line.startswith("31.") for line in lines), lines)


class FullWidthTildePeriodTest(unittest.TestCase):
    """전각 물결표 `～`(U+FF5E)·`〜`(U+301C) 기간 — 2026-12-12 점검.

    부산 학교인력채용 `pen-job-1186245` 본문은 "기간: 2026.12.11.(금) 16:00 ～ 2026.12.16.(수) 10:00"
    처럼 한글 입력기의 전각 물결표를 썼다. 구분자 문자 클래스에 두 글자가 없어 기간을 통째로 놓쳤고,
    `/open`·D-day·JobPosting 에서 빠져 '기간 확인'으로 남았다.
    """

    BODY = "채용 기간: 2026.12.11.(금) 16:00 ～ 2026.12.16.(수) 10:00\n가. 원서접수: 2026.12.11.～12.16."

    def test_fullwidth_tilde(self):
        self.assertEqual(
            normalize.parse_period("기간: 2026.12.11.(금) 16:00 ～ 2026.12.16.(수) 10:00", posted_at="2026-12-11"),
            ("2026-12-11", "2026-12-16"),
        )

    def test_wave_dash(self):
        self.assertEqual(
            normalize.parse_period("접수기간: 2026.12.11〜2026.12.16"),
            ("2026-12-11", "2026-12-16"),
        )

    def test_body_with_both_tildes(self):
        self.assertEqual(normalize.parse_period(self.BODY, posted_at="2026-12-11"), ("2026-12-11", "2026-12-16"))

    def test_deadline_follows_fullwidth_range(self):
        text = "기간: 2026.12.11.(금) 16:00 ～ 2026.12.16.(수) 10:00까지"
        self.assertEqual(normalize.parse_deadline(text, posted_at="2026-12-11"), "2026-12-16")


class SummaryCleanupTest(unittest.TestCase):
    """카드 리드 정리 — 2026-12-12 점검(리드가 원문 그대로인 글 23%)."""

    def test_title_plus_notice_filler_is_dropped(self):
        self.assertEqual(
            normalize.tidy_summary(
                "2027학년도 대명여자고등학교 기간제교사 및 시간강사 채용 공고 ※ 기타 자세한 사항은 공고문을 참조바랍니다.",
                title="2027학년도 대명여자고등학교 기간제교사 및 시간강사 채용",
            ),
            "",
        )

    def test_duplicated_title_and_attachment_count(self):
        self.assertEqual(
            normalize.tidy_summary(
                "2027학년도 남성여자고등학교 기간제교사 채용 공고 2027학년도 남성여자고등학교 기간제교사 채용 공고1부.",
                title="2027학년도 남성여자고등학교 기간제교사 채용",
            ),
            "",
        )

    def test_real_sentence_survives_filler(self):
        self.assertEqual(
            normalize.strip_filler("접수는 12월 17일 13시까지입니다. ※ 자세한 사항은 붙임 참조"),
            "접수는 12월 17일 13시까지입니다.",
        )
        self.assertEqual(
            normalize.strip_filler("2026년 맞춤형복지 매뉴얼을 붙임과 같이 알려드립니다."),
            "2026년 맞춤형복지 매뉴얼.",
        )
        self.assertEqual(
            normalize.tidy_summary(
                "부산한별학교가 겨울방학 방과후학교 외부강사 7명을 모집한다. 서류는 12월 17일 12시 도착분까지 낸다.",
                title="2026학년도 부산한별학교 겨울방학 중 방과후학교 개인위탁 외부강사 모집",
            ),
            "부산한별학교가 겨울방학 방과후학교 외부강사 7명을 모집한다. 서류는 12월 17일 12시 도착분까지 낸다.",
        )

    def test_short_summary_not_overlapping_title_is_kept(self):
        # 있는 정보를 지우지 않는다 — 제목과 겹치지 않는 짧은 요약은 그대로
        self.assertEqual(normalize.tidy_summary("기간제·공무직 자료", title="공공부문 비정규직 처우개선 가이드라인"), "기간제·공무직 자료")
        self.assertEqual(normalize.tidy_summary("지침", title="2026년도 공무원 주택임차비 지원 계획"), "지침")

    def test_plain_summary_passes_through(self):
        text = "2026년 서울특별시교육청 공무원 및 기간제교원 맞춤형복지 업무처리 지침이다. 기본 1,100점이다."
        self.assertEqual(normalize.tidy_summary(text, title="2026년 공무원 및 기간제교원 맞춤형복지 업무처리 지침"), text)


class TitleAndAlwaysPeriodTest(unittest.TestCase):
    """제목 파일명 밑줄·상시 정기 접수 문구 (2026-12-11 점검)."""

    def test_tidy_title_removes_file_name_underscore(self):
        self.assertEqual(
            normalize.tidy_title("부산항공고등학교 공무원결원대체(시설관리실무사_기간제) 채용"),
            "부산항공고등학교 공무원결원대체(시설관리실무사 기간제) 채용",
        )
        self.assertEqual(normalize.tidy_title("2026_맞춤형복지_운영계획"), "2026 맞춤형복지 운영계획")
        # 영문 코드의 밑줄은 그대로 둔다 (주소·식별자)
        self.assertEqual(normalize.tidy_title("a_b 코드"), "a_b 코드")
        self.assertEqual(normalize.tidy_title(None), "")

    def test_always_period_phrase(self):
        # 전북 공무원 주택임차비 — 원문 "상시 접수·지원"
        self.assertEqual(normalize.always_period_phrase("상시 접수·지원 · 지원기간 2년(2년 범위 내 1회 연장)"), "상시 접수·지원")
        self.assertEqual(
            normalize.always_period_phrase("상시 접수(매월 1~15일 신청, 25일 선정 통지, 말일경 송금) · 지원기간 2년"),
            "상시 접수(매월 1~15일 신청, 25일 선정 통지, 말일경 송금)",
        )
        self.assertEqual(normalize.always_period_phrase("매월 1일 ~ 15일까지 신청"), "매월 1일 ~ 15일까지 신청")
        self.assertEqual(normalize.always_period_phrase("2026. 12. 9. ~ 12. 11. 18:00"), "")
        # '상시근로자'는 상시 접수가 아니다
        self.assertEqual(normalize.always_period_phrase("상시근로자 5인 미만 사업장"), "")


class FutureYearTypoTest(unittest.TestCase):
    """공고문 연도 오기 — 게시일보다 1년 이상 뒤 날짜를 요일 표기와 대조해 1년 앞당긴다 (2026-12-19 장평중)."""

    # `pen-job-1186897` 공고문 그대로 — 계약기간(2027.3.1.~2028.2.28.)과 시험 일정(2027년 12월 23(수) 등),
    # 그리고 접수 기간(2027년 12월 18일∼ 12월 22일)이 한 문서에 있다. 요일은 2026년과 맞는다.
    JANGPYEONG = (
        "장평중학교 공고 제2026 - 58호 "
        "다. 계약기간: 2027. 3. 1.~ 2028. 2. 28. "
        "1) 서류심사: 2027년 12월 23(수) (면접대상자 개별통보) "
        "2) 면접심사: 2027년 12월 24일(목) 15:20, 체육관 "
        "나. 합격자 발표: 2027년 12월 24일(목) (합격자 개별 통보) "
        "5 | | 응시원서 접수 가. 기간: 2027년 12월 18일∼ 12월 22일[5일간], 12:00까지 "
        "나. 접수방법: 장평중학교 2층 교무실, 이메일 접수"
    )

    def test_jangpyeong_period_is_corrected_by_weekday(self):
        self.assertEqual(
            normalize.parse_period(self.JANGPYEONG, posted_at="2026-12-18"),
            ("2026-12-18", "2026-12-22"),
        )
        self.assertEqual(
            normalize.parse_application_period(self.JANGPYEONG, posted_at="2026-12-18"),
            ("2026-12-18", "2026-12-22"),
        )

    def test_deadline_typo_is_corrected(self):
        # 2026-12-18(금) · 2026-12-22(화) — 적힌 요일이 1년 전 해와 맞는다
        text = "접수기간: 2027. 12. 18.(금) ~ 2027. 12. 22.(화) 12:00까지"
        self.assertEqual(normalize.parse_period(text, posted_at="2026-12-18"), ("2026-12-18", "2026-12-22"))
        self.assertEqual(normalize.parse_deadline(text, posted_at="2026-12-18"), "2026-12-22")

    def test_genuine_next_year_kept_when_weekday_matches(self):
        # 2027-12-20(월)·2027-12-24(금) — 적힌 해와 요일이 맞으므로 고치지 않는다
        text = "접수기간: 2027. 12. 20.(월) ~ 2027. 12. 24.(금) 18:00까지"
        self.assertEqual(normalize.parse_period(text, posted_at="2026-12-18"), ("2027-12-20", "2027-12-24"))

    def test_no_weekday_evidence_keeps_date_and_flags_suspect(self):
        text = "접수기간: 2027. 12. 18. ~ 2027. 12. 22."
        self.assertEqual(normalize.parse_period(text, posted_at="2026-12-18"), ("2027-12-18", "2027-12-22"))
        self.assertTrue(normalize.future_date_suspect("2027-12-22", posted_at="2026-12-18"))
        # 1년이 안 되는 내년 초 날짜(게시일 2026-12-28 → 2027-01-05)는 오기 후보가 아니다
        self.assertFalse(normalize.future_date_suspect("2027-01-05", posted_at="2026-12-28"))

    def test_contract_period_and_cross_year_range_untouched(self):
        text = "가. 계약기간: 2027. 3. 1. ~ 2028. 2. 28.\n나. 서류접수: 2026. 12. 11. ~ 12. 16."
        self.assertEqual(normalize.parse_period(text, posted_at="2026-12-09"), ("2026-12-11", "2026-12-16"))
        self.assertEqual(
            normalize.parse_period("접수기간: 12. 30. ~ 2027. 1. 5.", posted_at="2026-12-28"),
            ("2026-12-30", "2027-01-05"),
        )
