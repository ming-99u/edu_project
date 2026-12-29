"""2026-12-29 점검 — 교원모아 수정 4건.

* gne_job:20261228090916163 마감일이 면접일(2027-01-09)로 오추출 — 게시판 본문 첫 '…까지'가
  "면접시험 일시: 2027. 1. 9.(토) 08:30까지 입실 완료" 였다. 실제 서류 제출 마감은 2027-01-04.
  → normalize.parse_deadline 일정 문맥 제외 + pipeline 이 guide.deadline(첨부 명시 마감)을 우선.
* 같은 글 doc_type material — 제목 "…채용 … 면접시험 시행계획" 이 자료형 제목 낱말(시행계획)에 걸렸다.
  → refine.doc_kind: 채용·시험 낱말이 있으면 '시행계획'만으로 자료형으로 보지 않는다.
"""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import normalize, pipeline, refine  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402

GNE_JOB_ID = "gne_job:20261228090916163"
GNE_JOB_NAME = "2027년 제1회 경상남도교육청 교육공무직원 채용 1차 필기시험 합격자 발표 및 2차 면접시험 시행계획"

# 20261228090916163 게시판 본문 앞부분 (2026-12-28 수집 원문)
GNE_JOB_BODY = (
    "2027년 제1회 경상남도교육청 교육공무직원 채용 1차 필기시험 합격자 발표 및 2차 면접시험 시행계획을 공고합니다.\n"
    "(2027년 제1회 경상남도교육청 교육공무직원 채용 1차 필기시험 합격자 조회 바로가기)\n"
    "1. 면접시험 일시: 2027. 1. 9.(토) 08:30까지 입실 완료\n"
    "- 시험장은 면접 당일 07:30부터 입실 가능\n"
    "2. 경력증명서 제출(해당자)\n"
    "- 제2차 면접시험 경력 가산 대상자는 2027. 1. 4.(월) 16:00까지 경력증명서를 제출\n"
    "- 세부사항은 공고문 5~6쪽 확인\n"
    "3. 면접시험 응시표 출력\n"
    "- 2026. 12. 28.(월) 16:00부터 「온라인교직원채용시스템」에서 출력 가능\n"
)

# 첨부 공고문 1._공고문.pdf 에서 명시 마감 줄 (refine._explicit_deadline 이 읽는 줄)
GNE_JOB_ATTACHMENT = (
    "- 5 -\n"
    "2 1차 필기시험 합격자 서류 제출(해당자에 한함)\n"
    "제출기한: 합격자 발표 이후 ~ 2027. 1. 4.(월) 16:00까지\n"
    "※ 마감일(2027. 1. 4.) 16:00까지 전자우편 도착분에 한함\n"
    "제출대상: 교육복지사, 전문상담사, 특수교육실무원\n"
    "일시: 2027. 1. 9.(토) 09:40 ~ ※ 응시자는 면접 당일 08:30까지 입실 완료하여야 합니다.\n"
)

GNE_JOB_GUIDE = {
    "headline": "경남 교육공무직원 1차 필기 합격자 345명 발표 — 2차 면접 2027. 1. 9. 창원기계공업고",
    "quick": {"who": "1차 필기시험 합격자 345명", "when": "2차 면접 2027. 1. 9. · 경력증명서 제출 2027. 1. 4. 16:00까지"},
    "deadline": {
        "date": "2027-01-04",
        "label": "마감",
        "text": "마감일(2027. 1. 4.) 16:00까지 전자우편 도착분에 한함",
    },
    "doc_type": "notice",
}


class ScheduleDeadlineTest(unittest.TestCase):
    """면접·시험·입실 일정의 '…까지'는 마감일이 아니다."""

    def test_gne_job_body_reads_submission_deadline(self):
        self.assertEqual(normalize.parse_deadline(GNE_JOB_BODY, posted_at="2026-12-28"), "2027-01-04")

    def test_interview_time_alone_is_not_a_deadline(self):
        text = "1. 면접시험 일시: 2027. 1. 9.(토) 08:30까지 입실 완료\n- 시험장은 07:30부터 입실 가능"
        self.assertIsNone(normalize.parse_deadline(text, posted_at="2026-12-28"))

    def test_deadline_word_beats_interview_word_in_same_line(self):
        # 같은 줄에 면접 낱말이 있어도 제출·마감·접수 같은 기한 낱말이 있으면 마감이다
        text = "- 제2차 면접시험 경력 가산 대상자는 2027. 1. 4.(월) 16:00까지 경력증명서를 제출"
        self.assertEqual(normalize.parse_deadline(text, posted_at="2026-12-28"), "2027-01-04")

    def test_plain_deadline_still_read(self):
        self.assertEqual(
            normalize.parse_deadline("원서 접수는 2026. 12. 10.(목) 16:00까지", posted_at="2026-12-01"),
            "2026-12-10",
        )
        self.assertEqual(
            normalize.parse_deadline("접수기간: 2026. 12. 4.(금) ~ 2026. 12. 10.(목) 15:00까지"),
            "2026-12-10",
        )

    def test_attachment_deadline_still_read(self):
        self.assertEqual(normalize.parse_deadline(GNE_JOB_ATTACHMENT, posted_at="2026-12-28"), "2027-01-04")


class GuideDeadlinePriorityTest(unittest.TestCase):
    """첨부 공고문의 명시 마감(guide.deadline)이 있으면 본문에서 읽은 날짜보다 우선한다."""

    def _program(self, **kwargs) -> NormalizedProgram:
        base = dict(
            source="gne_job",
            source_id="20261228090916163",
            name=GNE_JOB_NAME,
            url="https://www.gne.go.kr/user/bbs/BD_selectBbs.do?q_bbsSn=1254&q_bbsDocNo=20261228090916163",
            summary="면접시험 시행계획을 공고합니다.",
            posted_at="2026-12-28",
            deadline="2027-01-09",  # 게시판 본문의 면접 입실 시각을 마감으로 읽은 값
            extra={"body_text": GNE_JOB_BODY},
        )
        base.update(kwargs)
        return NormalizedProgram(**base)

    def test_guide_deadline_overrides_board_deadline_when_no_apply_end(self):
        row = pipeline.program_to_row(self._program(), guide=dict(GNE_JOB_GUIDE))
        self.assertEqual(row["deadline"], "2027-01-04")
        self.assertIsNone(row["apply_end"])

    def test_apply_end_keeps_period(self):
        program = self._program(apply_start="2026-12-28", apply_end="2027-01-05", deadline="2027-01-05")
        row = pipeline.program_to_row(program, guide=dict(GNE_JOB_GUIDE))
        self.assertEqual(row["deadline"], "2027-01-05")
        self.assertEqual(row["apply_end"], "2027-01-05")

    def test_without_guide_deadline_board_value_stays(self):
        guide = {k: v for k, v in GNE_JOB_GUIDE.items() if k != "deadline"}
        row = pipeline.program_to_row(self._program(), guide=guide)
        self.assertEqual(row["deadline"], "2027-01-09")

    def test_explicit_deadline_reads_attachment(self):
        found = refine._explicit_deadline(GNE_JOB_ATTACHMENT)
        self.assertIsNotNone(found)
        self.assertEqual(found["date"], "2027-01-04")


class DocKindRecruitPlanTest(unittest.TestCase):
    """채용·시험 '시행계획'은 자료형 계획서가 아니라 공고형이다."""

    def test_recruit_exam_plan_is_notice(self):
        self.assertEqual(refine.doc_kind(GNE_JOB_NAME), refine.DOC_NOTICE)
        self.assertEqual(refine.doc_kind("2027년 제1회 ○○교육청 교육공무직원 채용시험 시행계획 공고"), refine.DOC_NOTICE)
        self.assertEqual(refine.doc_kind("2027학년도 기간제교원 채용 필기시험 시행계획"), refine.DOC_NOTICE)

    def test_transfer_plan_stays_material(self):
        self.assertEqual(refine.doc_kind("2027년 교육공무직원 전보시행 계획"), refine.DOC_MATERIAL)

    def test_recruit_title_with_other_material_word_stays_material(self):
        # 시행계획 말고 다른 자료형 낱말(운영계획·지침)이 함께 있으면 자료형 그대로
        self.assertEqual(refine.doc_kind("2027년 채용 운영계획"), refine.DOC_MATERIAL)
        self.assertEqual(refine.doc_kind("채용 업무 처리 지침"), refine.DOC_MATERIAL)

    def test_existing_material_titles_unchanged(self):
        for title in (
            "2026년 교육공무직원 맞춤형복지제도 운영계획",
            "2026년 단체협약 해설 및 이행계획",
            "2025. 생활임금위원회 회의결과",
        ):
            self.assertEqual(refine.doc_kind(title), refine.DOC_MATERIAL, title)


if __name__ == "__main__":
    unittest.main()
