"""2026-12-26 점검 — 사례 문장 마감일 오추출(2014-02-28) · 새 팁 접속부사/원문 옮김 검사.

* gne_biz:20260921090459902 /api/programs 마감일 '2014-02-28' — 첨부의 경력 산정 사례 문장
  "A학교 2013.3.1.~ 2014.2.28.까지 (기간제, 대체 등) 1년 근무 후 퇴사"를 parse_deadline 이 집었다.
  사례 문맥은 건너뛰고, deadline 이 apply_start 보다 앞서면 apply_end 로 보정한다.
* 육아시간 팁이 "따라서 …" 로 시작 — 문두 접속부사 반려 + 접속부사·양끝 구두점을 걷어 낸 원문 비교.
"""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import normalize, pipeline, reviews  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402

# 20260921090459902 첨부에서 오추출을 만든 부분(경력 산정 사례 + 대체인력 지원 기간)을 짧게 옮긴 것
GNE_ATTACHMENT = (
    "③ [채용 전 인정 경력 있는 경우]-총 경력에 합산하나, 현 기관(학교) 무기계약 기준 차등 산출\n"
    "◼ A학교 2013.3.1.~ 2014.2.28.까지 (기간제, 대체 등) 1년 근무 후 퇴사(주15시간 이상)\n"
    "B학교 2022.3.1.(무기계약 채용)~ 현재까지 근무 중. 2027.3.1. 전보 시\n"
    "◼ 2014.3.1.~ 2021.2.28.까지 기간제, 대체 등으로 경력 7년 보유(주15시간 이상)\n"
    "◼ A학교 2021.3.1.~, 2022.3.1.(무기계약 채용)~ 현재까지 근무 중, 2024.3.1.~ 2025.2.28.(1년)까지 휴직 경력이 있을 경우\n"
    "- 2023.2.28.까지의 점수 인정 | 월 0.16점\n"
    "◦ 교육복지과-2529(2026.2.26.) 「[알림] 2026년 학교급식 대체인력 지원 사업 및 대체인력 지원 신청 안내」\n"
    "- 대체인력 지원 기간: 2026.3.1.~2027.2.28.\n"
    "- 대상자: 전담인력으로 선정된 조리실무사\n"
)


def _program(**kwargs) -> NormalizedProgram:
    base = dict(
        source="gne_biz",
        source_id="20260921090459902",
        name="2027년 교육공무직원 전보시행 계획",
        url="https://www.gne.go.kr/user/bbs/BD_selectBbs.do?q_bbsSn=1464&q_bbsDocNo=20260921090459902",
        summary="2027년 교육공무직원 전보시행 계획을 붙임과 같이 안내드립니다.",
        posted_at="2026-09-21",
    )
    base.update(kwargs)
    return NormalizedProgram(**base)


class CaseSentenceDeadlineTest(unittest.TestCase):
    def test_case_sentences_are_not_deadline(self):
        # 사례 문장의 "…까지" — 2014-02-28 · 2021-02-28 · 2025-02-28 · "까지의" 를 마감일로 읽지 않는다
        self.assertIsNone(normalize.parse_deadline(GNE_ATTACHMENT, posted_at="2026-09-21"))

    def test_real_deadline_still_read(self):
        self.assertEqual(normalize.parse_deadline("원서 접수는 2026. 12. 10.(목) 16:00까지", posted_at="2026-12-01"), "2026-12-10")
        self.assertEqual(
            normalize.parse_deadline("채용공고: 2026. 12. 4.(금) ~ 12.10.(목) 16:00까지", posted_at="2026-12-01"),
            "2026-12-10",
        )
        self.assertIsNone(normalize.parse_deadline("2023.2.28.까지의 점수 인정", posted_at="2026-12-01"))

    def test_application_period_comes_from_explicit_years(self):
        # apply_start 2026-03-01 은 연도 물림이 아니라 원문에 두 해가 다 적힌 구간이다
        start, end = normalize.parse_application_period(GNE_ATTACHMENT, posted_at="2026-09-21")
        self.assertEqual((start, end), ("2026-03-01", "2027-02-28"))


class DeadlineGuardTest(unittest.TestCase):
    def test_deadline_before_start_becomes_apply_end(self):
        self.assertEqual(pipeline._sane_deadline("2014-02-28", "2026-03-01", "2027-02-28"), "2027-02-28")
        # 정상 값·문구 마감·시작일 없음은 그대로
        self.assertEqual(pipeline._sane_deadline("2026-12-10", "2026-12-01", "2026-12-10"), "2026-12-10")
        self.assertEqual(pipeline._sane_deadline("상시 접수", "2026-12-01", "2026-12-10"), "상시 접수")
        self.assertEqual(pipeline._sane_deadline("2014-02-28", None, "2027-02-28"), "2014-02-28")
        self.assertEqual(pipeline._sane_deadline(None, "2026-03-01", "2027-02-28"), None)

    def test_program_to_row_fixes_deadline(self):
        program = _program(attachment_text=GNE_ATTACHMENT)
        row = pipeline.program_to_row(program)
        self.assertEqual(row["apply_start"], "2026-03-01")
        self.assertEqual(row["apply_end"], "2027-02-28")
        self.assertEqual(row["deadline"], "2027-02-28")

    def test_program_to_row_guards_board_deadline(self):
        # 게시판 단계에서 이미 2014-02-28 이 deadline 으로 들어온 경우도 apply_start 보다 앞서면 보정한다
        program = _program(apply_start="2026-03-01", apply_end="2027-02-28", deadline="2014-02-28")
        row = pipeline.program_to_row(program)
        self.assertEqual(row["deadline"], "2027-02-28")


class TipConjunctionTest(unittest.TestCase):
    BODY = (
        "육아시간 알아보다가 알게 된 것들. 따라서 초등학교 3학년에 진학했더라도 아직 만 8세라면 "
        "만 9세 생일 전날까지 육아시간을 사용할 수 있더라. 숫자는 소속 교육청 안내와 공고문에서 한 번 더 보는 게 좋다."
    )

    def test_conjunction_start_is_rejected(self):
        problems = reviews.validate_tip(
            {"headline": "육아시간 — 신청 전에 알았으면", "body": self.BODY, "topic": "childcare-hours"}
        )
        self.assertTrue(any("접속부사" in p for p in problems), problems)

    def test_verbatim_ignores_leading_conjunction(self):
        source = (
            "초등학교 3학년에 진학했더라도 아직 만 8세라면 만 9세 생일 전날까지 육아시간을 사용할 수 있습니다. "
            "그 밖의 안내."
        )
        body = (
            "육아시간 알아보다가 알게 된 것들. 따라서 초등학교 3학년에 진학했더라도 아직 만 8세라면 "
            "만 9세 생일 전날까지 육아시간을 사용할 수 있습니다. 숫자는 소속 교육청 안내를 보세요."
        )
        problems = reviews.validate_tip(
            {"headline": "육아시간 — 신청 전에 알았으면", "body": body, "topic": "childcare-hours"},
            source_text=source,
        )
        self.assertTrue(any("그대로" in p for p in problems), problems)

    def test_rewrite_drops_leading_conjunction(self):
        blog = (
            "육아시간은 만 8세 이하 자녀가 있으면 신청할 수 있습니다. "
            "따라서 초등학교 3학년에 진학했더라도 아직 만 8세라면 육아시간을 사용할 수 있습니다. "
            "신청은 NEIS 결재로 올렸어요."
        )
        tip = reviews.rewrite_tip(blog, reviews.topic_of("childcare-hours"), seed="s-1")
        for sentence in tip["body"].split(". "):
            self.assertFalse(sentence.lstrip().startswith("따라서"), tip["body"])
        self.assertEqual(reviews.validate_tip(tip, source_text=blog), [])

    def test_audit_rows_flags_conjunction(self):
        rows = [
            {"id": "1", "topic": "childcare-hours", "headline": "육아시간 — 신청 전에 알았으면", "body": self.BODY, "source_title": "육아시간 안내"},
        ]
        audited = reviews.audit_rows(rows)
        self.assertTrue(any("접속부사" in p for p in audited[0]["problems"]), audited[0]["problems"])


if __name__ == "__main__":
    unittest.main()
