"""CLI 수집 왕복 — 첨부는 '저장할 글'에 받는가(네트워크·키 없이)."""

from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import cli, enrich, pipeline  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402

NOTICE = """[지침.hwpx]
2026년 맞춤형복지제도 운영계획

4. 적용 대상
❍ 충청북도교육감 소속 공무원

추진절차
① 재직기간 중 건강검진 완료 ② (붙임3) 내 [서식2] 신청서 및
③ 증빙자료 확인 ④ 점수배정 내부결재
"""


def program(source_id: str, posted_at: str) -> NormalizedProgram:
    return NormalizedProgram(
        source="cbe_welfare",
        source_id=source_id,
        name=f"지침 {source_id}",
        url=f"https://cutis.cbe.go.kr/dept-23/na/ntt/selectNttInfo.do?nttSn={source_id}&mi=11230",
        category="맞춤형복지",
        region="충북",
        provider="충청북도교육청",
        summary="맞춤형복지제도 운영계획",
        posted_at=posted_at,
        attachments=[{"name": "지침.hwpx", "url": "https://cutis.cbe.go.kr/upload/a.hwpx"}],
    )


class CollectOrderTest(unittest.TestCase):
    """예전에는 수집 직후 앞쪽 12건에서 첨부를 받은 뒤 정렬·절단해서, 버려질 글에 첨부 비용을 쓰고
    실제로 저장되는 글은 본문 없이 남았다(2026-12-01 실측 6/20건)."""

    class FakeBoard:
        source = type("Source", (), {"label": "충청북도교육청 노사정책과 맞춤형복지"})()

        def __init__(self, *args, **kwargs):
            pass

        def collect(self, **kwargs):
            # 게시판은 최신 글이 뒤에 오기도 한다 — 정렬 전 순서를 일부러 뒤집어 둔다
            return [program("1001", "2026-01-05"), program("1003", "2026-03-02"), program("1002", "2026-02-11")]

    def test_attachments_go_to_rows_that_are_kept(self):
        captured: list[str] = []

        def fake_enrich(programs, **_kwargs):
            captured.extend(item.source_id for item in programs)
            for item in programs:
                item.attachment_text = NOTICE
            return enrich.EnrichStats(tried=len(captured), ok=len(captured))

        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "programs.json"
            with mock.patch("edu_data.cli.adapter", return_value=self.FakeBoard()):
                with mock.patch("edu_data.cli.enrich.enrich", side_effect=fake_enrich):
                    with contextlib.redirect_stdout(io.StringIO()):
                        code = cli.main(
                            [
                                "collect",
                                "--force",
                                "--source",
                                "cbe_welfare",
                                "--out",
                                str(out),
                                "--limit",
                                "2",
                                "--attachments",
                                "5",
                            ]
                        )
            self.assertEqual(code, 0)
            self.assertEqual(captured, ["1003", "1002"], "최신 2건(남는 글)에만 첨부를 받는다")
            rows = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual([row["source_id"] for row in rows], ["1003", "1002"])
            self.assertTrue(all(row["attachment_text"] for row in rows), "저장된 글은 본문이 있어야 한다")
            self.assertTrue(all((row.get("guide") or {}).get("practice") for row in rows), "절차까지 이어진다")



def closed_notice(source_id: str, *, apply_end: str | None = None) -> NormalizedProgram:
    """마감 판단용 글 — 첨부 본문이 있어 가공까지 갈 수 있는 모양으로 둔다."""
    return NormalizedProgram(
        source="cbe_welfare",
        source_id=source_id,
        name=f"2026년 맞춤형복지 안내 {source_id}",
        url=f"https://cutis.cbe.go.kr/x?nttSn={source_id}",
        category="맞춤형복지",
        region="충북",
        provider="충청북도교육청",
        summary="복지점수와 단체보험 기준을 정한 운영계획",
        posted_at="2026-11-30",
        apply_end=apply_end,
        attachment_text=NOTICE,
    )


class CollectSkipClosedTest(unittest.TestCase):
    """collect — 이미 마감된 글은 첨부·limit 자리를 쓰지 않는다(2026-12-04)."""

    class FakeBoard:
        source = type("Source", (), {"label": "충청북도교육청 노사정책과 맞춤형복지"})()

        def __init__(self, items):
            self.items = items

        def collect(self, **kwargs):
            return list(self.items)

    def _run(self, extra: list[str], *, out: pathlib.Path):
        board = self.FakeBoard(
            [
                closed_notice("closed", apply_end="2026-12-01"),
                closed_notice("today", apply_end="2026-12-04"),
                closed_notice("open", apply_end="2026-12-20"),
                closed_notice("unknown"),
            ]
        )
        enriched: list[str] = []

        def fake_enrich(programs, **_kwargs):
            enriched.extend(item.source_id for item in programs)
            return enrich.EnrichStats(tried=len(enriched), ok=len(enriched))

        buffer = io.StringIO()
        with (
            mock.patch("edu_data.cli.adapter", return_value=board),
            mock.patch("edu_data.cli.enrich.enrich", side_effect=fake_enrich),
            contextlib.redirect_stdout(buffer),
        ):
            code = cli.main(
                [
                    "collect",
                    "--force",
                    "--source",
                    "cbe_welfare",
                    "--limit",
                    "0",
                    "--per-source",
                    "0",
                    "--attachments",
                    "3",
                    "--today",
                    "2026-12-04",
                    "--no-refine",
                    "--out",
                    str(out),
                    *extra,
                ]
            )
        return code, enriched, buffer.getvalue(), json.loads(out.read_text(encoding="utf-8"))

    def test_closed_post_is_dropped_before_attachments(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "programs.json"
            code, enriched, printed, rows = self._run([], out=out)
        self.assertEqual(code, 0)
        self.assertIn("이미 마감된 글 1건 제외", printed)
        self.assertNotIn("closed", enriched, "마감된 글에는 첨부를 받지 않는다")
        self.assertEqual([row["source_id"] for row in rows], ["today", "open", "unknown"])

    def test_include_closed_keeps_everything(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "programs.json"
            code, enriched, printed, rows = self._run(["--include-closed"], out=out)
        self.assertEqual(code, 0)
        self.assertNotIn("제외", printed)
        self.assertIn("closed", enriched)
        self.assertEqual([row["source_id"] for row in rows], ["closed", "today", "open", "unknown"])
        by_id = {row["source_id"]: row for row in rows}
        self.assertEqual(by_id["closed"]["status"], "expired", "마감된 글은 상태가 expired 로 남는다")


class ApplyRefinedExpireTest(unittest.TestCase):
    """apply-refined — 반영이 끝나면 마감 지난 글을 DB 에서 내린다(기존 글 마감 갱신 유지)."""

    def _row(self) -> dict:
        return pipeline.program_to_row(
            closed_notice("open", apply_end="2026-12-20"),
            guide={"headline": "요약", "attachment_summary": "요약", "quality": {"attachment_chars": 800}},
        )

    def _db(self, calls: list[str], *, retired_rows: list[dict] | None = None):
        class FakeDb:
            def __init__(self) -> None:
                self.retired: list[list[str]] = []

            def upsert_program(self, payload):
                return "updated"

            def apply_refined(self, payload):
                return "applied"

            def expire_programs(self, today, *, dry_run=False):
                calls.append(today)
                return 2

            def visible_program_sources(self):
                return list(retired_rows or [])

            def retire_programs(self, ids):
                self.retired.append(list(ids))
                return len(ids)

        return FakeDb()

    def _apply(self, extra: list[str], db) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "refined.json"
            path.write_text(json.dumps([self._row()], ensure_ascii=False), encoding="utf-8")
            buffer = io.StringIO()
            with (
                mock.patch("edu_data.cli.Supabase.from_env", return_value=db),
                contextlib.redirect_stdout(buffer),
            ):
                code = cli.main(["apply-refined", "--in", str(path), "--no-indexnow", *extra])
        return code, buffer.getvalue()

    def test_sweep_runs_after_apply(self):
        calls: list[str] = []
        code, printed = self._apply(["--today", "2026-12-04"], self._db(calls))
        self.assertEqual(code, 0)
        self.assertEqual(calls, ["2026-12-04"])
        self.assertIn("마감 지난 자료 2건 내림", printed)

    def test_no_expire_skips_sweep(self):
        calls: list[str] = []
        code, printed = self._apply(["--no-expire"], self._db(calls))
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertNotIn("마감 지난 자료", printed)

    def test_retire_sweep_runs_after_apply(self):
        """소스 목록에서 빠진 소스의 글도 반영 끝에 같이 내려간다(2026-12-05)."""
        db = self._db([], retired_rows=[{"id": "goe-press-2383555", "source": "goe_press", "status": "published"}])
        code, printed = self._apply([], db)
        self.assertEqual(code, 0)
        self.assertEqual(db.retired, [["goe-press-2383555"]])
        self.assertIn("은퇴 소스 글 1건 내림", printed)

    def test_retire_sweep_can_be_switched_off(self):
        db = self._db([], retired_rows=[{"id": "goe-press-2383555", "source": "goe_press", "status": "published"}])
        code, printed = self._apply(["--no-retire"], db)
        self.assertEqual(code, 0)
        self.assertEqual(db.retired, [])
        self.assertNotIn("은퇴 소스", printed)


if __name__ == "__main__":
    unittest.main()
