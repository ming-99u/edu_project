"""2차 가공 — 원문에 있는 값만 뽑는지."""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import refine  # noqa: E402

TEXT = """[2026년 공무원 맞춤형복지제도 운영계획.hwpx]
2026년 공무원 맞춤형 복지제도 운영 계획
3. 적용기간: 2026. 1. 1.~12. 31.
❍ 자율항목 복지점수 청구 마감: 2026. 12. 15.
4. 적용 대상
❍ 충청북도교육감 소속 공무원
❍ 사립 중·고·특수학교 교직원(교원, 사무직원)
❍ 교육공무직원, 기간제교원은 별도 지침 적용
5. 적용 제외
❍ 주 평균 20시간 미만 근무자
가. 기본복지점수: 1,000점 일률 배정
나. 가족복지점수: 배우자 100점, 자녀 첫째 50점
제출서류: 신청서, 재직증명서, 가족관계증명서
❍ 복지점수는 당해 연도에만 사용할 수 있고 다음 연도로 이월되지 않습니다.
❍ 문의처: 충청북도교육청 노사정책부 043-290-2203
"""


class BuildGuideTest(unittest.TestCase):
    def setUp(self):
        self.program = {
            "name": "2026년 공무원 맞춤형복지제도 운영계획",
            "provider": "충청북도교육청",
            "url": "https://cutis.cbe.go.kr/dept-23/na/ntt/selectNttInfo.do?nttSn=1569968&mi=11230",
            "attachment_text": TEXT,
            "attachments": [
                {"name": "2026년 공무원 맞춤형복지제도 운영계획.hwpx", "url": "https://cutis.cbe.go.kr/upload/a.hwpx"},
                {"name": "첨부파일없음.hwp", "url": "https://cutis.cbe.go.kr/upload/none.hwp"},
                {"name": "사진.jpg", "url": "https://cutis.cbe.go.kr/upload/photo.jpg"},
            ],
        }
        self.guide = refine.build_guide(self.program)

    def test_quick(self):
        quick = self.guide["quick"]
        self.assertEqual(quick["who"], "충청북도교육감 소속 공무원")
        self.assertIn("1,000점", quick["amount"])
        self.assertEqual(quick["when"], "적용기간: 2026. 1. 1.~12. 31.")
        self.assertEqual(quick["where"], "충청북도교육청 홈페이지")

    def test_checklist_stops_at_next_section(self):
        checklist = self.guide["checklist"]
        self.assertIn("충청북도교육감 소속 공무원", checklist)
        self.assertIn("사립 중·고·특수학교 교직원(교원, 사무직원)", checklist)
        self.assertNotIn("적용 제외", checklist)
        self.assertFalse(any("20시간 미만" in c for c in checklist), checklist)

    def test_documents_and_forms(self):
        self.assertIn("신청서", " ".join(self.guide["documents"]))
        names = [f["name"] for f in self.guide["forms"]]
        self.assertEqual(names, ["2026년 공무원 맞춤형복지제도 운영계획.hwpx"], "자리표시·이미지는 빼고 문서만")

    def test_mistakes_and_contact(self):
        self.assertTrue(any("이월" in m or "마감" in m for m in self.guide["mistakes"]))
        self.assertIn("043-290-2203", self.guide["contact"])
        self.assertTrue(any("문의" in f["q"] for f in self.guide["faq"]))

    def test_sources_point_to_original(self):
        self.assertEqual(self.guide["sources"][0]["url"], self.program["url"])

    def test_no_attachment_keeps_guide_without_forms(self):
        guide = refine.build_guide({"name": "안내", "attachment_text": ""})
        self.assertNotIn("forms", guide)
        self.assertNotIn("quick", guide)
        self.assertEqual(guide["headline"], "안내")

    def test_columns_from_guide(self):
        columns = refine.columns_from_guide(self.guide)
        self.assertEqual(columns["target"], "충청북도교육감 소속 공무원")
        self.assertIn("1,000점", columns["amount"])
        self.assertTrue(columns["documents"])
        self.assertEqual(columns["guide"]["version"], refine.GUIDE_VERSION)


class AmountGuardTest(unittest.TestCase):
    """'얼마' 칸의 깨진 값 가드 (2026-12-08).

    실제 카드: "급식비 월 만원15 월 만원16 원 인상10,000" — 표 칸 순서가 뒤집혀 숫자와 단위가 붙었다.
    """

    def test_broken_table_value_is_replaced(self):
        self.assertEqual(refine.sane_amount("급식비 월 만원15 월 만원16 원 인상10,000"), "")
        self.assertEqual(refine.display_amount("급식비 월 만원15 월 만원16 원 인상10,000"), "원문 확인")

    def test_normal_values_pass(self):
        for value in (
            "복지점수 1점 = 1천원",
            "지원금액 월 30만원",
            "월 15만원 ~ 16만원",
            "1,000점",
            # 실제 라이브 값 — 만/억이 붙은 금액도 정상이다 (2026-12-08 jbe-budget·cbe-labor)
            "최고 5천만원, 이자율 연 0.5% · 2026년 지원 규모 53명 26억 5천만원(예정)",
            "2026년 생활임금 시급 12,177원",
            "1억 5천만원",
            "월 20시간",
        ):
            self.assertEqual(refine.sane_amount(value), value)
            self.assertEqual(refine.display_amount(value), value)

    def test_empty_stays_empty(self):
        self.assertEqual(refine.display_amount(""), "")
        self.assertEqual(refine.sane_amount(""), "")

    def test_columns_drop_broken_amount(self):
        # 목록 카드에 큰 글씨로 나가는 값 — 깨졌으면 비운다
        columns = refine.columns_from_guide({"quick": {"amount": "급식비 월 만원15 원 인상10,000"}})
        self.assertEqual(columns["amount"], "")

    def test_build_guide_replaces_broken_amount(self):
        text = "\n".join([
            "2026년 급식비 지원 안내",
            "급식비 월 만원15 월 만원16 원 인상10,000",
            "지원 대상: 교육공무직원",
        ])
        guide = refine.build_guide({"name": "2026년 급식비 지원 안내", "attachment_text": text})
        self.assertEqual((guide.get("quick") or {}).get("amount"), "원문 확인")


class PitfallsTest(unittest.TestCase):
    """'자주 막히는 함정' 칸 — 법령 조문·정의·목차·질문은 올리지 않고, 기한·이월·환수·증빙만 남긴다."""

    def test_statute_and_definition_sentences_are_dropped(self):
        # 2026-12-02 실제 수집분(충북 단체협약 해설·교육부 가이드라인)이 화면에 그대로 올라갔던 문장
        text = "\n".join([
            "제5조(휴가의 종류) 휴가는 다음 각 호와 같다.",
            "공무원의 재직기간은 제3조에 따른다.",
            "임금은 근속수당을 제외한 통상임금으로 지급한다.",
            "월할 계산은 그 해의 복지점수를 12월로 나누어 계산한다.",
        ])
        self.assertEqual(refine._mistakes(text), [])

    def test_table_fragments_headings_and_questions_are_dropped(self):
        text = "\n".join([
            "사용자와 근로자가 근로하기로 정한 날로서 휴일\u2024휴가 등을 제외한",
            "1일 8시간, 1주 40시간 초과할 수 없음(휴게시간 제외)",
            "Ⅳ. 복지점수의 환수 18",
            "문 1. 사립학교는 적용이 제외되는지?",
            "문 10. 방학을 제외한 실 근로기간이 기준인지?",
            "에서 제외하며, 근무 평가를 하지 않음으로 인한 불이익을 주지 않는다.",
        ])
        self.assertEqual(refine._mistakes(text), [])

    def test_protective_rules_are_not_pitfalls(self):
        text = "\n".join([
            "교육청은 근로자의 임금을 삭감하여서는 아니 된다.",
            "시스템 마감으로 인하여 환수 내역 등록은 불요",
            "해당 재직기간이 경과할 경우 사용하지 못한 일수는 다음 재직기간으로 이월하여 사용 가능함",
        ])
        self.assertEqual(refine._mistakes(text), [])

    def test_real_pitfalls_are_kept_deadline_first(self):
        text = "\n".join([
            "❍ 복지점수는 당해 연도에만 사용할 수 있고 다음 연도로 이월되지 않습니다.",
            "❍ 초과 사용한 점수는 환수한다.",
            "❍ 자율항목 복지점수 청구 마감: 2026. 12. 15.",
        ])
        mistakes = refine._mistakes(text)
        self.assertTrue(mistakes)
        self.assertIn("마감", mistakes[0], mistakes)
        self.assertTrue(any("이월" in m for m in mistakes), mistakes)
        self.assertTrue(any("환수" in m for m in mistakes), mistakes)

    def test_same_sentence_is_listed_once(self):
        text = "\n".join([
            "마감일 이후 청구 및 지급은 불가합니다.",
            "마감일 이후 청구 및 지급은 불가합니다.",
            "복지점수 이월 금지",
        ])
        mistakes = refine._mistakes(text)
        self.assertEqual(len(mistakes), 2, mistakes)

    def test_exception_line_survives(self):
        text = "2015.2.28. 이전 채용된 근로자라도 위 3종 휴직을 제외한 모든 휴직은 맞춤형복지 적용 제외 유의"
        self.assertTrue(refine._mistakes(text))


if __name__ == "__main__":
    unittest.main()


class AttachmentCleanupTest(unittest.TestCase):
    """첨부 앞 3줄(목차)·사례 문장·목차 점선이 요약·서류·함정 칸에 남지 않는지 (2026-12-05)."""

    TEXT = """[2026년 지침.pdf]
차 례
Ⅰ. 적용 대상 ···································· 1
Ⅱ. 복지점수 ···································· 5
- 1 -
Ⅰ. 적용 대상
❍ 충청북도교육감 소속 공무원
제출서류: 신청서 ················· 3
제출서류: 재직증명서
❍ 자율항목 복지점수 청구 마감: 2026. 12. 15.
(사례1) 09:10분 출근 : 유연근무 신청 불가
복지점수는 다음 연도로 이월되지 않습니다.
"""

    def setUp(self):
        self.program = {
            "name": "2026년 지침",
            "summary": "",
            "attachment_text": self.TEXT,
            "attachments": [],
        }
        self.guide = refine.build_guide(self.program)

    def test_summary_has_no_toc_or_hollow_line(self):
        summary = self.guide.get("attachment_summary", "")
        self.assertNotIn("····", summary)
        self.assertNotIn("차 례", summary)
        self.assertNotIn("붙임과 같이", summary)

    def test_documents_strip_leader_dots(self):
        docs = self.guide.get("documents") or []
        self.assertIn("신청서", docs)
        for doc in docs:
            self.assertNotIn("····", doc)
            self.assertFalse(doc.endswith("3"), doc)

    def test_pitfalls_skip_case_sentences(self):
        mistakes = self.guide.get("mistakes") or []
        self.assertFalse(any("유연근무 신청 불가" in m for m in mistakes), mistakes)
        self.assertTrue(any("이월되지 않습니다" in m for m in mistakes), mistakes)

    def test_excerpt_is_clean_and_visible_copy(self):
        excerpt = self.guide.get("attachment_excerpt") or ""
        self.assertIn("충청북도교육감 소속 공무원", excerpt)
        self.assertNotIn(".pdf]", excerpt)
        self.assertNotIn("····", excerpt)

    def test_guide_version_bumped_for_requeue(self):
        self.assertEqual(self.guide["version"], refine.GUIDE_VERSION)
        self.assertGreaterEqual(refine.GUIDE_VERSION, 2)


JOB_TEXT = """2027년 부산한솔학교 운전원(공무원결원대체) 채용 공고
| 구분 | 운전원 (공무원 결원대체) | 4명 | 2027. 1. 1.~2027. 12. 31. (1년, 기간제) | 방학중비근무 | 서류 심사 | 실기 심사 | 면접 심사 |
1. 채용인원: 4명
2. 계약기간: 2027. 1. 1. ~ 2027. 12. 31.(1년, 기간제)
3. 접수기간: 2026. 12. 4.(금) ~ 2026. 12. 10.(목) 10:00
- 대상: 1차 서류심사 합격자
- 일시: 2026. 12. 11.(금) 개별 연락해서 면접 시간 조정
- 준비 사항: 10분 정도 분량의 수업 시연 준비
"""


class LeaveDaysAmountTest(unittest.TestCase):
    """휴가 지침의 '얼마' 칸 — 금액이 아니라 일수다 (2026-12-09).

    일 단위를 모르는 탓에 장기재직·학습휴가 지침이 "기준·금액: 원문 확인" 으로만 나왔다.
    """

    def test_day_count_is_a_figure(self):
        text = (
            "장기재직휴가 운영 지침\n"
            "재직기간별 부여일수\n"
            "5년 이상 10년 미만 : 5일\n"
            "10년 이상 15년 미만 : 10일\n"
        )
        figure = refine._figure(text)
        self.assertIn("5일", figure)
        self.assertNotEqual(refine.display_amount(figure), refine.AMOUNT_FALLBACK)

    def test_money_still_wins_and_broken_table_still_rejected(self):
        self.assertEqual(refine.display_amount("기본복지점수 900점"), "기본복지점수 900점")
        self.assertEqual(
            refine.display_amount("급식비 월 만원15 월 만원16 원 인상10,000"), refine.AMOUNT_FALLBACK
        )

    def test_date_is_not_a_day_count(self):
        # 2026-12-10: date '일'을 일수로 읽어 '얼마' 칸에 "2026년 12월 9일"이 올라갔다(하루 6건)
        self.assertEqual(refine.sane_amount("2026년 12월 9일"), "")
        self.assertEqual(refine.sane_amount("2026. 12. 9. ~ 2026. 12. 20."), "")
        self.assertEqual(refine.display_amount("2026년 12월 9일"), refine.AMOUNT_FALLBACK)
        # 진짜 일수는 그대로 남는다
        self.assertEqual(refine.sane_amount("5~25일"), "5~25일")

    def test_figure_skips_a_date_line(self):
        text = (
            "부산광역시교육청 2026년 12월 9일\n"
            "원서 접수는 2026년 12월 15일 17시까지다.\n"
            "상담 수당: 1회기 55,000원(40분 기준)\n"
        )
        figure = refine._figure(text)
        self.assertNotIn("2026년 12월", figure)
        self.assertIn("55,000원", figure)


class JobPostingTest(unittest.TestCase):
    """채용 공고(pen_job·gne_job) — 표 덤프·면접 일정이 자격 칸으로 새지 않게 (2026-12-07)."""

    def setUp(self):
        self.guide = refine.build_guide(
            {
                "name": "2027년 부산한솔학교 운전원(공무원결원대체) 채용",
                "provider": "부산광역시교육청",
                "attachment_text": JOB_TEXT,
            }
        )

    def test_when_is_the_period_not_the_table_row(self):
        when = self.guide["quick"]["when"]
        self.assertIn("접수기간", when)
        self.assertIn("2026. 12. 10.", when)
        self.assertNotIn("|", when)
        self.assertNotIn("방학중비근무", when)

    def test_interview_schedule_is_not_eligibility(self):
        quick = self.guide["quick"]
        self.assertNotIn("who", quick)
        self.assertNotIn("checklist", self.guide)
        self.assertIn("면접", quick.get("schedule", ""))

    def test_period_label_is_never_dumped_whole(self):
        period = refine._period(JOB_TEXT)
        self.assertLessEqual(len(period), 80)
        self.assertNotIn("|", period)

    def test_summary_lead_keeps_first_sentence(self):
        from edu_data import normalize

        lead = normalize.tidy_lead("2027학년도 동래초등학교 시간강사 채용 계획을 다음과 같이 공고합니다. 1. 접수 기간: 2026. 12. 4.")
        self.assertEqual(lead, "2027학년도 동래초등학교 시간강사 채용 계획을 다음과 같이 공고합니다.")
        numbered = normalize.tidy_lead("2027년 부산한솔학교 운전원 채용 공고 1. 채용인원: 4명 2. 계약기간: 2027. 1. 1.")
        self.assertEqual(numbered, "2027년 부산한솔학교 운전원 채용 공고")
