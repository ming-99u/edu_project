"""2026-12-23 점검 — pen_job:1187161 신청기간 오추출(계약기간) · consecutive_failures 하루 +2 버그.

* 게시판 본문이 "3. 채용 기간 : 2027.3.1.~2028.2.29." 뿐이면 parse_period 가 그 계약기간을
  신청 기간으로 골라 apply_end=2028-02-29 가 됐다(실제 접수 2026.12.21.~12.28. 12:00).
  첨부의 "5 | | 응시원서 접수 / 가. 기간: …" 구간을 읽는 parse_application_period 로 넘어가야 한다.
* edu_source_status.source_status_of 의 select 에 last_attempt 가 빠져 같은 날 두 번째 실행
  (apply-refined 2회)마다 consecutive_failures 가 +1 씩 늘었다(실제 17일인데 20).
"""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import cli, normalize  # noqa: E402
from edu_data.supabase import Supabase  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]

# pen.go.kr 1187161 게시판 본문(실측) — 계약기간 하나만 있고 접수 구간이 없다
BOARD_BODY = (
    "2027학년도 감만중학교 학교스포츠클럽 강사를 채용하고자 다음과 같이 공고합니다.\n"
    "1. 모집종목: 축구, 농구, 배드민턴, 탁구\n"
    "2. 선발 인원 : 4명\n"
    "3. 채용 기간 : 2027.3.1.~2028.2.29.\n"
    "기타 자세한 사항은 첨부파일 채용공고문을 확인하십시오."
)
BOARD_TITLE = "2027학년도 감만중학교 학교스포츠클럽 강사 채용 공고"

# 첨부 공고문(2027학년도 감만중학교 스포츠클럽 강사 채용 공고.hwpx)의 해당 부분
ATTACHMENT = (
    "1 | | 채용개요\n"
    "학교스포츠클럽 강사 | 4 | 축구 탁구 농구 배드민턴 | 1~3학년 | 4시간 | ⦁시간당 30,000원\n"
    "3 | | 근무조건\n"
    "가. 신분: 중학교 스포츠강사\n"
    "다. 계약기간: 2027. 3. 1.~ 2028. 2. 29.(교육과정 운영 상황에 따라 변경 가능)\n"
    "4 | | 시험일정 및 합격자 발표\n"
    "1) 서류심사: 2026년 12월 21일(월) ~ 12월 28일(월) 12:00 공고,\n"
    "2) 면접심사: 2026년 12월 29일(화) 16:10, 본교 2층 다온실\n"
    "5 | | 응시원서 접수\n"
    "가. 기간: 2026년 12월 21일(월) ~ 12월 28일(월) 12:00\n"
    "나. 장소: 감만중학교 행정실\n"
)


class PenJob1187161PeriodTest(unittest.TestCase):
    def test_board_contract_period_is_not_application_period(self):
        # 2026-12-23 라이브: apply_start=2027-03-01 · apply_end=2028-02-29 오추출
        self.assertEqual(
            normalize.parse_period(f"{BOARD_TITLE}\n{BOARD_BODY}", posted_at="2026-12-22"),
            (None, None),
        )
        self.assertIsNone(normalize.parse_deadline(BOARD_BODY, posted_at="2026-12-22"))

    def test_attachment_application_period_from_header_line(self):
        # 라벨이 "응시원서 접수" 머리글 아래 "가. 기간:" 줄에 떨어져 있어도 접수 구간을 읽는다
        start, end = normalize.parse_application_period(ATTACHMENT, posted_at="2026-12-22")
        self.assertEqual((start, end), ("2026-12-21", "2026-12-28"))

    def test_contract_only_attachment_is_not_application_period(self):
        text = "다. 계약 기간: 2027. 3. 1. ~ 2028. 2. 29.\n나. 접수일: 2026. 12. 21."
        self.assertEqual(normalize.parse_application_period(text, posted_at="2026-12-22"), (None, None))

    def test_hiring_notice_label_still_reads_period(self):
        # "채용공고: …" 는 계약기간이 아니라 공고문에 적힌 접수 구간 — 예전처럼 읽는다
        text = "3. 채용공고: 2026. 12. 4.(금) ~ 12.10.(목) 16:00까지"
        self.assertEqual(normalize.parse_period(text), ("2026-12-04", "2026-12-10"))


class FakeStatusDb(Supabase):
    """네트워크 없이 source_status_of 쿼리와 같은 날 두 번 기록을 재현한다."""

    def __init__(self):
        super().__init__("https://example.supabase.co", "service-key")
        self.rows: dict[str, dict] = {}
        self.paths: list[str] = []

    def _request(self, method, path, payload=None, *, prefer=None):  # type: ignore[override]
        self.paths.append(path)
        if method == "GET":
            return list(self.rows.values())
        if method == "POST":
            self.rows[str(payload["source"])] = dict(payload)
            return None
        return None


class SourceStatusSelectTest(unittest.TestCase):
    def test_source_status_of_selects_last_attempt(self):
        db = FakeStatusDb()
        db.source_status_of("jbe_budget")
        self.assertIn("last_attempt", db.paths[-1], "last_attempt 가 없으면 같은 날 재시도 가드가 늘 None 을 받는다")

    def test_two_runs_same_day_add_only_one_day(self):
        db = FakeStatusDb()
        db.rows["jbe_budget"] = {
            "source": "jbe_budget",
            "status": "failed",
            "last_attempt": "2026-12-21T22:09:59+00:00",
            "consecutive_failures": 16,
        }
        # 오늘 두 번째 실행 — 첫 번째 기록이 last_attempt(오늘)를 남긴다
        cli._record_source_status(db, "jbe_budget", status="failed", ok=False, failures=1, note="x")
        cli._record_source_status(db, "jbe_budget", status="failed", ok=False, failures=2, note="x")
        self.assertEqual(db.rows["jbe_budget"]["consecutive_failures"], 17)


class FixSqlTest(unittest.TestCase):
    def test_fix_sql_includes_period_and_failure_updates(self):
        sql = (ROOT / "tools" / "fix_1223_edu_1187161_and_jbe.sql").read_text(encoding="utf-8")
        self.assertIn("'pen_job:1187161'", sql)
        self.assertIn("apply_start = '2026-12-21'", sql)
        self.assertIn("apply_end   = '2026-12-28'", sql)
        self.assertIn("deadline    = '2026-12-28'", sql)
        self.assertIn("consecutive_failures = 17", sql)
        self.assertIn("'jbe_budget'", sql)


if __name__ == "__main__":
    unittest.main()
