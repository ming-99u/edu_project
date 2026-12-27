"""2026-12-20 점검 — 인천 ice_labor 차단 가드 · source_status · edu_collect_runs · deadline 마감."""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import cli, collect_guard, http  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402
from edu_data.sources import SOURCES, adapter  # noqa: E402
from edu_data.sources.egov_board import blocked_reason  # noqa: E402

META_REFRESH = (
    '<html><head><meta http-equiv="refresh" '
    'content="0;url=https://ice.go.kr/ice/law/main.do"></head></html>'
)


class BlockedResponseTest(unittest.TestCase):
    def test_detects_meta_refresh_shell(self):
        reason = blocked_reason(META_REFRESH)
        self.assertIn("메타 리프레시", reason)
        self.assertIn("ice.go.kr/ice/law/main.do", reason)

    def test_normal_list_page_is_not_blocked(self):
        html = "<table>" + ("<a class=\"nttInfoBtn\" data-id=\"1\">글</a>" * 50) + "</table>" * 200
        self.assertEqual(blocked_reason(html), "")

    def test_tiny_non_list_response_is_flagged(self):
        self.assertIn("짧은 응답", blocked_reason("<html><body>접근이 제한되었습니다</body></html>"))

    def test_ice_labor_entries_raise_blocked_error(self):
        board = adapter("ice_labor")
        self.assertIsInstance(board, type(adapter("cbe_welfare")))
        with mock.patch.object(http, "get_text", return_value=META_REFRESH):
            with self.assertRaises(http.BlockedError):
                board.entries(1)

    def test_ice_labor_uses_browser_headers(self):
        self.assertTrue(getattr(SOURCES["ice_labor"], "use_browser_headers", False))
        self.assertGreaterEqual(int(getattr(SOURCES["ice_labor"], "min_expected", 0)), 5)
        seen: dict = {}

        def fake_get(url, params=None, **kwargs):
            seen.update(kwargs)
            return "<html>" + ("x" * 1000) + "<a class=\"nttInfoBtn\" data-id=\"1\">t</a></html>"

        with mock.patch.object(http, "get_text", fake_get):
            adapter("ice_labor").entries(1)
        self.assertIn("Mozilla", seen["headers"]["User-Agent"], "해외 차단 대비 브라우저 UA 를 보낸다")
        # 2026-12-24: 302 한 홉을 줄이러고 www.ice.go.kr 를 바로 부른다 — Referer 도 그 호스트다
        self.assertEqual(seen["headers"]["Referer"], "https://www.ice.go.kr")
        self.assertEqual(SOURCES["ice_labor"].base_url, "https://www.ice.go.kr")


class GuardFailCountTest(unittest.TestCase):
    def test_fail_count_increments_and_resets(self):
        state: dict = {}
        collect_guard.mark(state, "jbe_budget", ok=False, error="RemoteDisconnected")
        collect_guard.mark(state, "jbe_budget", ok=False, error="RemoteDisconnected")
        self.assertEqual(state["sources"]["jbe_budget"]["fail_count"], 2)
        collect_guard.mark(state, "jbe_budget", ok=True, count=3)
        self.assertEqual(state["sources"]["jbe_budget"]["fail_count"], 0)


class FakeDb:
    def __init__(self, previous: dict | None = None):
        self.status_rows: list[dict] = []
        self.runs: list[dict] = []
        self.previous = previous or {}

    def source_status_of(self, source: str) -> dict:
        return self.previous

    def upsert_source_status(self, row: dict) -> None:
        self.status_rows.append(row)

    def log_run(self, row: dict) -> None:
        self.runs.append(row)

    # apply-refined 경로용
    def program_states(self, ids=None):
        return []

    def expire_programs(self, today, *, dry_run=False):
        return 0

    def published_program_titles(self):
        return []

    def published_program_meta(self):
        return []

    def patch_program(self, program_id, fields, *, content_hash):
        return False

    def mark_cancelled(self, ids):
        return len(ids)

    def visible_program_sources(self):
        return []

    def retire_programs(self, ids):
        return len(ids)


def sample_program(source_id: str, source: str = "ice_labor") -> NormalizedProgram:
    return NormalizedProgram(
        source=source,
        source_id=source_id,
        name=f"2026년 교육공무직원 복무 안내 {source_id}",
        url=f"https://ice.go.kr/x?nttSn={source_id}",
        category="기간제·공무직",
        region="인천",
        provider="인천광역시교육청",
        summary="복무 안내",
        posted_at="2026-12-19",
    )


class SourceStatusRecordTest(unittest.TestCase):
    def _run_collect(self, board, *, extra: list[str] | None = None, state_path: pathlib.Path | None = None):
        db = FakeDb()
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "programs.json"
            state = state_path or (pathlib.Path(tmp) / "state.json")
            with (
                mock.patch("edu_data.cli.adapter", return_value=board),
                mock.patch("edu_data.cli.Supabase.from_env", return_value=db),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                code = cli.main(
                    [
                        "collect",
                        "--force",
                        "--source",
                        "ice_labor",
                        "--limit",
                        "0",
                        "--per-source",
                        "0",
                        "--attachments",
                        "0",
                        "--no-refine",
                        "--out",
                        str(out),
                        "--state",
                        str(state),
                        *(extra or []),
                    ]
                )
        return code, db

    def test_blocked_source_is_recorded_and_not_silent(self):
        class BlockedBoard:
            source = type("Source", (), {"label": "인천광역시교육청 노사협력과 자료실", "min_expected": 5})()

            def __init__(self, *args, **kwargs):
                pass

            def collect(self, **kwargs):
                raise http.BlockedError("게시판 목록이 차단 응답입니다 — 메타 리프레시만 반환(77바이트)")

        code, db = self._run_collect(BlockedBoard())
        self.assertEqual(code, 1, "받으려던 게시판이 전부 실패했으면 실패로 끝난다")
        row = db.status_rows[-1]
        self.assertEqual(row["source"], "ice_labor")
        self.assertEqual(row["status"], "blocked")
        self.assertEqual(row["consecutive_failures"], 1)
        self.assertIn("메타 리프레시", row["note"])
        self.assertEqual(db.runs[-1]["errors"], 1)
        self.assertIn("메타 리프레시", db.runs[-1]["note"])

    def test_zero_results_below_min_expected_is_blocked(self):
        class EmptyBoard:
            source = type("Source", (), {"label": "인천광역시교육청 노사협력과 자료실", "min_expected": 5})()

            def __init__(self, *args, **kwargs):
                pass

            def collect(self, **kwargs):
                return []

        code, db = self._run_collect(EmptyBoard())
        self.assertEqual(code, 1)
        row = db.status_rows[-1]
        self.assertEqual(row["status"], "blocked")
        self.assertIn("0건", row["note"])

    def test_success_records_ok_and_collect_run(self):
        class OkBoard:
            source = type("Source", (), {"label": "인천광역시교육청 노사협력과 자료실", "min_expected": 5})()

            def __init__(self, *args, **kwargs):
                pass

            def collect(self, **kwargs):
                return [sample_program(str(i)) for i in range(6)]

        code, db = self._run_collect(OkBoard())
        self.assertEqual(code, 0)
        row = db.status_rows[-1]
        self.assertEqual(row["status"], "ok")
        self.assertEqual(row["consecutive_failures"], 0)
        self.assertEqual(row["last_count"], 6)
        self.assertEqual(db.runs[-1]["source"], "ice_labor")
        self.assertEqual(db.runs[-1]["inserted"], 6)
        self.assertEqual(db.runs[-1]["errors"], 0)

    def test_jbe_failure_keeps_last_success_and_counts_consecutive(self):
        class FailBoard:
            source = type("Source", (), {"label": "전북특별자치도교육청 재무과 부서자료실"})()

            def __init__(self, *args, **kwargs):
                pass

            def collect(self, **kwargs):
                raise http.ApiError("서버가 연결을 끊었습니다(RemoteDisconnected, 3회 시도)")

        # 2026-12-22: consecutive_failures 는 실행 횟수가 아니라 연속 실패 '일수'(KST)
        # DB 에 어제까지 15일이 쌓여 있으면 오늘 첫 실패는 16일 — 상태 파일의 fail_count(13, 실행 횟수)는 쓰지 않는다
        prev_attempt = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).isoformat(timespec="seconds")
        db = FakeDb(
            previous={
                "last_success": "2026-12-05T22:00:00+00:00",
                "last_count": 9,
                "last_attempt": prev_attempt,
                "consecutive_failures": 15,
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state.json"
            state.write_text(
                json.dumps({"version": 1, "sources": {"jbe_budget": {"fail_count": 13, "last_attempt": "2026-12-19T22:00:00+00:00"}}}),
                encoding="utf-8",
            )
            with (
                mock.patch("edu_data.cli.adapter", return_value=FailBoard()),
                mock.patch("edu_data.cli.Supabase.from_env", return_value=db),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                code = cli.main(
                    [
                        "collect",
                        "--force",
                        "--source",
                        "jbe_budget",
                        "--limit",
                        "0",
                        "--per-source",
                        "0",
                        "--attachments",
                        "0",
                        "--no-refine",
                        "--out",
                        str(pathlib.Path(tmp) / "programs.json"),
                        "--state",
                        str(state),
                    ]
                )
        self.assertEqual(code, 1)
        row = db.status_rows[-1]
        self.assertEqual(row["source"], "jbe_budget")
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["consecutive_failures"], 16, "어제까지 15일 연속 실패 + 오늘 = 16일")
        self.assertEqual(row["last_success"], "2026-12-05T22:00:00+00:00", "실패 기록이 마지막 성공 시각을 지우지 않는다")


class ApplyRefinedRunLogTest(unittest.TestCase):
    def test_apply_refined_logs_collect_run(self):
        db = FakeDb()
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "refined.json"
            path.write_text("[]", encoding="utf-8")
            with (
                mock.patch("edu_data.cli.Supabase.from_env", return_value=db),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                code = cli.main(["apply-refined", "--in", str(path), "--no-indexnow", "--state", str(pathlib.Path(tmp) / "missing.json")])
        self.assertEqual(code, 0)
        self.assertTrue(db.runs, "edu_collect_runs 에 apply-refined 실행이 남는다")
        row = db.runs[-1]
        self.assertEqual(row["source"], "apply-refined")
        self.assertEqual(row["errors"], 0)
        self.assertIn("적재 0", row["note"])

    def test_apply_refined_syncs_source_status_from_collect_state(self):
        """수집 스텝에 DB 키가 없어도 apply-refined 스텝이 상태 파일을 읽어 source_status 를 남긴다."""
        db = FakeDb()
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state.json"
            state.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "sources": {
                            # KST 2026-12-20 08:00 실패(차단)
                            "ice_labor": {
                                "last_error": "BlockedError: 게시판 목록이 차단 응답입니다 — 메타 리프레시만 반환(77바이트)",
                                "last_attempt": "2026-12-19T23:00:00+00:00",
                                "fail_count": 1,
                            },
                            # KST 2026-12-20 07:00 성공
                            "cbe_welfare": {
                                "last_success": "2026-12-19T22:00:00+00:00",
                                "last_error": None,
                                "last_count": 10,
                                "fail_count": 0,
                            },
                            # 전날 기록만 남은 소스는 건드리지 않는다
                            "jbe_budget": {
                                "last_error": "ApiError: 서버가 연결을 끊었습니다",
                                "last_attempt": "2026-12-17T22:00:00+00:00",
                                "fail_count": 13,
                            },
                        },
                    }
                ),
                encoding="utf-8",
            )
            path = pathlib.Path(tmp) / "programs.json"
            path.write_text("[]", encoding="utf-8")
            with (
                mock.patch("edu_data.cli.Supabase.from_env", return_value=db),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                code = cli.main(
                    ["apply-refined", "--in", str(path), "--no-indexnow", "--today", "2026-12-20", "--state", str(state)]
                )
        self.assertEqual(code, 0)
        by_source = {row["source"]: row for row in db.status_rows}
        self.assertEqual(set(by_source), {"ice_labor", "cbe_welfare"})
        self.assertEqual(by_source["ice_labor"]["status"], "blocked")
        self.assertEqual(by_source["ice_labor"]["consecutive_failures"], 1)
        self.assertEqual(by_source["cbe_welfare"]["status"], "ok")
        self.assertEqual(by_source["cbe_welfare"]["last_count"], 10)
        summary = [row for row in db.runs if row["source"] == "collect"]
        self.assertEqual(len(summary), 1)
        self.assertEqual(summary[0]["errors"], 1)
        self.assertIn("정상 1 · 실패 1", summary[0]["note"])


if __name__ == "__main__":
    unittest.main()
