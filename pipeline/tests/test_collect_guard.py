"""하루 한 번만 수집한다 — 오늘(KST) 이미 정상 수집한 소스는 건너뛴다 (2026-12-06).

지키려는 것
  1) 수동 실행 뒤 예약 크론이 또 돌아도 교육청 게시판을 두 번 두드리지 않는다
  2) 저장 시각은 UTC 로 적히므로 **KST 날짜**로 비교한다 (07:00 KST = 22:00 UTC 전날)
  3) 실패만 하고 끝난 소스(`last_error`)는 막지 않는다 — 다시 받아야 한다
  4) 정말 한 번 더 받아야 할 때는 `--force` 로 지나간다
  5) 상태 파일이 없거나 깨졌으면 그냥 수집한다 (막는 쪽으로 실패하지 않는다)
"""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import cli, collect_guard  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402

TODAY = dt.date(2026, 12, 6)
# 2026-12-05 22:00 UTC = 2026-12-06 07:00 KST — 예약 크론이 도는 시각
TODAY_UTC = "2026-12-05T22:00:00+00:00"
YESTERDAY_UTC = "2026-12-05T03:00:00+00:00"
CODE = "cbe_welfare"


def program(source_id: str = "201") -> NormalizedProgram:
    return NormalizedProgram(
        source=CODE,
        source_id=source_id,
        name=f"2026년 맞춤형복지제도 운영 지침 {source_id}",
        url=f"https://cutis.cbe.go.kr/dept-23/na/ntt/selectNttInfo.do?nttSn={source_id}&mi=11230",
        region="충북",
        provider="충청북도교육청",
        posted_at="2026-12-01",
    )


class StateTest(unittest.TestCase):
    def test_kst_date_converts_utc_timestamp(self):
        self.assertEqual(collect_guard.kst_date(TODAY_UTC), TODAY)
        self.assertEqual(collect_guard.kst_date(YESTERDAY_UTC), dt.date(2026, 12, 5))
        self.assertEqual(collect_guard.kst_date("2026-12-06"), TODAY)
        self.assertIsNone(collect_guard.kst_date(None))
        self.assertIsNone(collect_guard.kst_date("어제"))

    def test_already_collected_today_reads_last_success(self):
        state = {"sources": {CODE: {"last_success": TODAY_UTC}}}
        self.assertTrue(collect_guard.already_collected_today(state, CODE, TODAY))
        self.assertFalse(collect_guard.already_collected_today(state, "jbe_budget", TODAY))
        self.assertFalse(
            collect_guard.already_collected_today({"sources": {CODE: {"last_success": YESTERDAY_UTC}}}, CODE, TODAY)
        )
        self.assertFalse(
            collect_guard.already_collected_today({"sources": {CODE: {"last_error": "RemoteDisconnected"}}}, CODE, TODAY)
        )

    def test_load_tolerates_missing_and_broken_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(collect_guard.load(pathlib.Path(tmp) / "none.json"), {"version": 1, "sources": {}})
            broken = pathlib.Path(tmp) / "broken.json"
            broken.write_text("[1, 2", encoding="utf-8")
            self.assertEqual(collect_guard.load(broken), {"version": 1, "sources": {}})

    def test_mark_writes_utc_and_keeps_history(self):
        state = collect_guard.mark(
            {"version": 1, "sources": {}}, CODE, ok=True, at=dt.datetime(2026, 12, 6, 7, 0, tzinfo=collect_guard.KST), count=4
        )
        self.assertEqual(state["sources"][CODE]["last_success"], "2026-12-05T22:00:00+00:00")
        state = collect_guard.mark(state, CODE, ok=False, error="RemoteDisconnected")
        self.assertEqual(state["sources"][CODE]["last_error"], "RemoteDisconnected")
        self.assertEqual(state["sources"][CODE]["last_success"], "2026-12-05T22:00:00+00:00")


class CollectOnceTest(unittest.TestCase):
    class CountingBoard:
        source = type("Source", (), {"label": "충청북도교육청 노사정책과 맞춤형복지"})()

        def __init__(self) -> None:
            self.calls = 0

        def collect(self, **_kwargs):
            self.calls += 1
            return [program()]

    def _run(self, args: list[str]) -> int:
        with contextlib.redirect_stdout(io.StringIO()):
            return cli.main(args)

    def test_skips_when_collected_today(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state.json"
            collect_guard.save(state, {"version": 1, "sources": {CODE: {"last_success": TODAY_UTC}}})
            out = pathlib.Path(tmp) / "programs.json"
            board = self.CountingBoard()
            with mock.patch("edu_data.cli.adapter", return_value=board):
                code = self._run(
                    [
                        "collect",
                        "--source",
                        CODE,
                        "--out",
                        str(out),
                        "--state",
                        str(state),
                        "--today",
                        TODAY.isoformat(),
                        "--no-refine",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertEqual(board.calls, 0, "오늘 이미 수집했으면 게시판을 부르지 않는다")
            self.assertEqual(json.loads(out.read_text(encoding="utf-8")), [], "빈 스냅샷을 남겨 다음 단계가 돌게 한다")

    def test_force_collects_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state.json"
            collect_guard.save(state, {"version": 1, "sources": {CODE: {"last_success": TODAY_UTC}}})
            board = self.CountingBoard()
            with mock.patch("edu_data.cli.adapter", return_value=board):
                code = self._run(
                    [
                        "collect",
                        "--source",
                        CODE,
                        "--out",
                        str(pathlib.Path(tmp) / "programs.json"),
                        "--state",
                        str(state),
                        "--today",
                        TODAY.isoformat(),
                        "--no-refine",
                        "--force",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertEqual(board.calls, 1)

    def test_collects_when_yesterday_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state.json"
            collect_guard.save(state, {"version": 1, "sources": {CODE: {"last_success": YESTERDAY_UTC}}})
            board = self.CountingBoard()
            with mock.patch("edu_data.cli.adapter", return_value=board):
                code = self._run(
                    [
                        "collect",
                        "--source",
                        CODE,
                        "--out",
                        str(pathlib.Path(tmp) / "programs.json"),
                        "--state",
                        str(state),
                        "--today",
                        TODAY.isoformat(),
                        "--no-refine",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertEqual(board.calls, 1)

    def test_success_is_recorded_after_collect(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state.json"
            with mock.patch("edu_data.cli.adapter", return_value=self.CountingBoard()):
                code = self._run(
                    [
                        "collect",
                        "--source",
                        CODE,
                        "--out",
                        str(pathlib.Path(tmp) / "programs.json"),
                        "--state",
                        str(state),
                        "--today",
                        TODAY.isoformat(),
                        "--no-refine",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertTrue(collect_guard.already_collected_today(collect_guard.load(state), CODE))

    def test_failed_source_is_recorded_and_retried(self):
        class BoomBoard:
            source = type("Source", (), {"label": "전북 재무과"})

            def collect(self, **_kwargs):
                raise ConnectionError("RemoteDisconnected")

        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state.json"
            with mock.patch("edu_data.cli.adapter", return_value=BoomBoard()):
                code = self._run(
                    [
                        "collect",
                        "--source",
                        CODE,
                        "--out",
                        str(pathlib.Path(tmp) / "programs.json"),
                        "--state",
                        str(state),
                        "--today",
                        TODAY.isoformat(),
                        "--no-refine",
                    ]
                )
            # 받으려던 게시판이 모두(여기서는 하나) 실패하면 1로 끝난다 — 그래도 이력·출력 파일은 남긴다(2026-12-13)
            self.assertEqual(code, 1, "받으려던 게시판이 모두 실패하면 실패로 끝난다")
            self.assertTrue((pathlib.Path(tmp) / "programs.json").exists(), "출력 파일은 남긴다")
            saved = collect_guard.load(state)
            self.assertIn("RemoteDisconnected", str(saved["sources"][CODE].get("last_error")))
            self.assertFalse(collect_guard.already_collected_today(saved, CODE, TODAY), "실패한 소스는 막지 않는다")

    def test_retry_only_failure_after_skips_is_not_a_failed_run(self):
        """2026-12-17: 오늘 이미 수집한 소스를 건너뛰고 남은 한 소스(jbe_budget 등)만 재시도해 실패해도
        하루 수집은 끝났으므로 전체 실행 실패(exit 1)로 남기지 않는다."""

        class BoomBoard:
            source = type("Source", (), {"label": "전북 재무과"})

            def collect(self, **_kwargs):
                raise ConnectionError("RemoteDisconnected")

        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state.json"
            collect_guard.save(state, {"version": 1, "sources": {CODE: {"last_success": TODAY_UTC}}})
            github_output = pathlib.Path(tmp) / "github_output"
            github_output.write_text("", encoding="utf-8")
            with (
                mock.patch("edu_data.cli.adapter", return_value=BoomBoard()),
                mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(github_output)}),
            ):
                buffer = io.StringIO()
                with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(io.StringIO()):
                    code = cli.main(
                        [
                            "collect",
                            "--source",
                            f"{CODE},jbe_budget",
                            "--out",
                            str(pathlib.Path(tmp) / "programs.json"),
                            "--state",
                            str(state),
                            "--today",
                            TODAY.isoformat(),
                            "--no-refine",
                        ]
                    )
            self.assertEqual(code, 0, "건너뛴 소스가 있으면 남은 재시도 실패만으로 실패로 끝내지 않는다")
            self.assertIn("전체 실패로 처리하지 않습니다", buffer.getvalue())
            self.assertIn("collect_result=skipped_retry_failed", github_output.read_text(encoding="utf-8"))
            saved = collect_guard.load(state)
            self.assertIn("RemoteDisconnected", str(saved["sources"]["jbe_budget"].get("last_error")))
