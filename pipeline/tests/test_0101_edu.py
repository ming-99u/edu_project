"""2027-01-01 점검 — 교원모아 파이프라인 수정 2건.

* `pen_welfare:1162036` 신청방법 파편 — 게시글 본문 "청구 방법**을** 붙임과 같이 안내드리니…" 에서
  라벨 뒤를 그대로 잘라 `apply_method="을 붙임과 같이 안내드리니, 보험 청구 시 활용하시기 바랍니다."`
  가 저장돼 `/api/programs`·에이전트에 그대로 나갔다.
  → normalize.sane_apply_method 가 조사로 시작하는 문장 꼬리를 버리고, extract_apply_method 는
    같은 본문에 제대로 된 라벨이 뒤에 있으면 그것을 쓴다. program_to_row·upsert_payload 에서도 한 번 더 거른다.

* `pen_job:1188313` apply_start 연도 오타 — 게시판 목록 필드 `2026-01-04` (첨부·본문 `2027. 1. 4.`).
  → refine.schedule_conflict 가 게시판 날짜를 연도 오타로 판정하면 chosen='attachment'·year_typo 로
    알리고, pipeline.program_to_row 가 그 필드만 첨부 날짜로 고친다.
"""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import normalize, pipeline, refine  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402
from edu_data.sources.egov_board import extract_apply_method  # noqa: E402

PEN_BODY = (
    "2026년 맞춤형복지 단체보험 청구 방법을 붙임과 같이 안내드리니, 보험 청구 시 활용하시기 바랍니다.\n"
    "- 대표보험사: 삼성화재\n"
    "- 문의처: ☎(콜센터) 1588-5114, (보상상담) 1600-0566\n"
    "- 보험금 청구: 우편접수 또는 삼성화재 홈페이지 및 모바일앱(Monimo)\n"
)

# pen_job:1188313 첨부 공고문 발췌 (2027-01-01 수집분 practice_text)
ATTACHMENT_1188313 = (
    "2027학년도 부산한별학교 한시적 정원 외 기간제 전문상담교사 채용 공고\n"
    "6. 원서 접수\n"
    "가. 기간: 2027. 1. 4.(월) ~ 2027. 1. 6.(수) 15:00\n"
    "나. 접수처: lovelybbaek@naver.com\n"
    "다. 접수방법: 방문접수, 우편접수, 온라인접수(이메일) 등\n"
)


class ApplyMethodFragmentTest(unittest.TestCase):
    def test_particle_fragment_is_dropped(self):
        self.assertEqual(normalize.sane_apply_method("을 붙임과 같이 안내드리니, 보험 청구 시 활용하시기 바랍니다."), "")
        self.assertEqual(normalize.sane_apply_method("를 참고하시기 바랍니다."), "")
        self.assertEqual(normalize.sane_apply_method("에 따라 신청"), "")
        self.assertEqual(normalize.sane_apply_method("하시기 바랍니다."), "")

    def test_real_method_is_kept(self):
        for value in ("방문접수, 우편접수, 이메일접수", "온라인 접수", "이메일 접수", "학교 결재", "우편 또는 홈페이지"):
            self.assertEqual(normalize.sane_apply_method(value), value, value)

    def test_extract_skips_broken_label(self):
        # 게시글 본문 "청구 방법을 붙임과 같이…" — 라벨 뒤가 조사로 시작하는 꼬리
        self.assertEqual(extract_apply_method(PEN_BODY), "")
        # 같은 본문에 제대로 된 라벨이 뒤에 있으면 그것을 쓴다
        body = PEN_BODY + "\n신청 방법: 우편접수 또는 삼성화재 홈페이지\n"
        self.assertEqual(extract_apply_method(body), "우편접수 또는 삼성화재 홈페이지")
        self.assertEqual(extract_apply_method("접수 방법: 방문 접수"), "방문 접수")

    def test_program_to_row_drops_fragment_from_old_rows(self):
        program = NormalizedProgram(
            source="pen_welfare",
            source_id="1162036",
            name="2026년 맞춤형복지 단체보험 청구",
            url="https://www.pen.go.kr/",
            summary="삼성화재 단체보험 청구 안내",
            apply_method="을 붙임과 같이 안내드리니, 보험 청구 시 활용하시기 바랍니다.",
        )
        row = pipeline.program_to_row(program)
        self.assertEqual(row["apply_method"], "")
        program.apply_method = "방문접수, 우편접수"
        row = pipeline.program_to_row(program)
        self.assertEqual(row["apply_method"], "방문접수, 우편접수")


class ScheduleConflictYearTypoTest(unittest.TestCase):
    BOARD_START = "2026-01-04"
    BOARD_END = "2027-01-06"

    def test_attachment_period_is_read(self):
        start, end = normalize.parse_application_period(ATTACHMENT_1188313, posted_at="2026-12-31")
        self.assertEqual((start, end), ("2027-01-04", "2027-01-06"))

    def test_year_typo_in_board_start_adopts_attachment(self):
        conflict = refine.schedule_conflict(
            self.BOARD_START, self.BOARD_END, ATTACHMENT_1188313, posted_at="2026-12-31"
        )
        self.assertIsNotNone(conflict)
        self.assertEqual(conflict["fields"], ["start"])
        self.assertEqual(conflict["year_typo"], ["start"])
        self.assertEqual(conflict["chosen"], "attachment")

    def test_ordinary_conflict_still_keeps_board(self):
        # 1188031 형 — 가까운 날짜 차이(8일)는 연도 오타가 아니라 플래그만 남긴다
        text = "가. 접수 기간: 2026. 12. 21.(월)"
        conflict = refine.schedule_conflict("2026-12-29", "2026-12-31", text, posted_at="2026-12-29")
        self.assertIsNotNone(conflict)
        self.assertEqual(conflict["chosen"], "board")
        self.assertNotIn("year_typo", conflict)

    def test_recent_board_date_is_not_year_typo(self):
        # 첨부와 달라도 게시판 날짜가 최근이면(1년 전 아님) 값을 바꾸지 않는다
        text = "접수 기간: 2027. 1. 4.(월) ~ 2027. 1. 6.(수)"
        conflict = refine.schedule_conflict("2026-12-29", "2027-01-06", text, posted_at="2026-12-29")
        self.assertIsNotNone(conflict)
        self.assertEqual(conflict["chosen"], "board")

    def test_stale_board_date_with_plausible_attachment(self):
        text = "접수 기간: 2027. 1. 4.(월) ~ 2027. 1. 6.(수)"
        conflict = refine.schedule_conflict("2025-11-01", "2027-01-06", text, posted_at="2026-12-31")
        self.assertIsNotNone(conflict)
        self.assertEqual(conflict["year_typo"], ["start"])
        self.assertEqual(conflict["chosen"], "attachment")

    def test_pipeline_corrects_apply_start(self):
        program = NormalizedProgram(
            source="pen_job",
            source_id="1188313",
            name="2027학년도 부산한별학교 한시적 정원 외 기간제 전문상담교사 채용",
            url="https://www.pen.go.kr/main/na/ntt/selectNttInfo.do?nttSn=1188313",
            category="기간제·공무직",
            region="부산",
            provider="부산광역시교육청",
            summary="원서는 2027. 1. 4.~1. 6. 15:00까지 이메일로 접수한다.",
            apply_start=self.BOARD_START,
            apply_end=self.BOARD_END,
            deadline=self.BOARD_END,
            posted_at="2026-12-31",
            attachment_text=ATTACHMENT_1188313,
        )
        row = pipeline.program_to_row(program)
        self.assertEqual(row["apply_start"], "2027-01-04", "게시판 목록 필드의 1년 오타를 첨부 값으로 고친다")
        self.assertEqual(row["apply_end"], "2027-01-06")
        self.assertEqual(row["deadline"], "2027-01-06")
        conflict = (row.get("extra") or {}).get("schedule_conflict") or {}
        self.assertEqual(conflict.get("chosen"), "attachment")
        self.assertEqual(conflict.get("board"), {"start": "2026-01-04", "end": "2027-01-06"})
        self.assertEqual(conflict.get("attachment"), {"start": "2027-01-04", "end": "2027-01-06"})

    def test_pipeline_leaves_ordinary_conflict_unchanged(self):
        program = NormalizedProgram(
            source="pen_job",
            source_id="1188031",
            name="2027학년도 학력인정 부산예원고등학교 기간제 교사 채용",
            url="https://www.pen.go.kr/main/na/ntt/selectNttInfo.do?nttSn=1188031",
            summary="원서는 2026. 12. 29.~12. 31. 17:00까지 이메일로 접수한다.",
            apply_start="2026-12-29",
            apply_end="2026-12-31",
            posted_at="2026-12-29",
            attachment_text=(
                "2027학년도 학력인정 부산예원고등학교 기간제교사 채용공고문\n"
                "1. 채용 과목 및 인원: 국어 1명, 영어 3명, 수학 1명, 과학 2명\n"
                "2. 채용 기간: 2027. 03. 01. ~ 2027. 12. 31.\n"
                "가. 접수 기간: 2026. 12. 21.(월)\n"
                "나. 접수 방법: 담당자 이메일로 접수\n"
            ),
        )
        row = pipeline.program_to_row(program)
        self.assertEqual(row["apply_start"], "2026-12-29")
        self.assertEqual(row["apply_end"], "2026-12-31")
        conflict = (row.get("extra") or {}).get("schedule_conflict") or {}
        self.assertEqual(conflict.get("chosen"), "board")


if __name__ == "__main__":
    unittest.main()
