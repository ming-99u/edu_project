"""2026-12-22 점검 — source_status.consecutive_failures 연속 실패 일수 · 12-21 보충 SQL 기록."""

from __future__ import annotations

import datetime as dt
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import cli, collect_guard  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]


class FakeStatusDb:
    def __init__(self, previous: dict | None = None):
        self.previous = previous or {}
        self.rows: list[dict] = []

    def source_status_of(self, source: str) -> dict:
        return self.previous

    def upsert_source_status(self, row: dict) -> None:
        self.rows.append(row)


class ConsecutiveFailureDaysTest(unittest.TestCase):
    """consecutive_failures 는 실행 횟수가 아니라 연속 실패 일수(KST)다 (2026-12-22).

    라이브: 전북 jbe_budget 이 실제 16일 연속 실패인데 하루 두 번(수동 + 지연 예약) 실행마다
    +1 해서 6으로 보였다. 같은 날 재시도는 그대로 두고 날짜가 바뀔 때만 +1 한다.
    """

    def _record(self, previous: dict, *, ok: bool = False, status: str = "failed") -> dict:
        db = FakeStatusDb(previous)
        cli._record_source_status(db, "jbe_budget", status=status, ok=ok, count=9 if ok else 0, failures=99, note="x")
        return db.rows[-1]

    def test_next_day_failure_adds_one_day(self):
        now = dt.datetime.now(dt.timezone.utc)
        prev_attempt = (now - dt.timedelta(days=1)).isoformat(timespec="seconds")
        row = self._record({"consecutive_failures": 16, "last_attempt": prev_attempt, "last_success": None})
        self.assertEqual(row["consecutive_failures"], 17)
        self.assertEqual(row["status"], "failed")

    def test_same_day_retry_keeps_day_count(self):
        now = dt.datetime.now(dt.timezone.utc)
        # 같은 날(KST) 재시도 — 상태 파일의 failures 값(99)도 실행 횟수라 무시한다
        row = self._record({"consecutive_failures": 16, "last_attempt": now.isoformat(timespec="seconds")})
        self.assertEqual(row["consecutive_failures"], 16)

    def test_first_failure_is_one_day(self):
        row = self._record({})
        self.assertEqual(row["consecutive_failures"], 1)
        row = self._record({"last_success": "2026-12-05T22:00:00+00:00", "last_count": 9})
        self.assertEqual(row["consecutive_failures"], 1)

    def test_success_resets_to_zero(self):
        row = self._record({"consecutive_failures": 16, "last_attempt": "2026-12-20T22:00:00+00:00"}, ok=True, status="ok")
        self.assertEqual(row["consecutive_failures"], 0)
        self.assertEqual(row["last_count"], 9)

    def test_kst_boundary_is_used_for_day_change(self):
        # UTC 2026-12-21 15:30 = KST 2026-12-22 00:30 (날이 바뀜)
        prev = "2026-12-21T14:59:00+00:00"  # KST 2026-12-21 23:59
        self.assertEqual(collect_guard.kst_date(prev), dt.date(2026, 12, 21))
        self.assertEqual(collect_guard.kst_date("2026-12-21T15:30:00+00:00"), dt.date(2026, 12, 22))


class FixSqlRecordTest(unittest.TestCase):
    """12-21 보충 실행한 guide.headline 보정이 SQL 파일에도 남아 있는지(멱등)."""

    def test_fix_sql_includes_headline_update(self):
        sql = (ROOT / "tools" / "fix_1221_edu_cancel_false_positive.sql").read_text(encoding="utf-8")
        self.assertIn("jsonb_set(", sql)
        self.assertIn("'{headline}'", sql)
        self.assertIn("guide->>'headline'", sql)
        self.assertIn("채용 재공고'::text", sql)


if __name__ == "__main__":
    unittest.main()
