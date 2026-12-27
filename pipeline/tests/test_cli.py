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

            def program_states(self, ids=None):
                return []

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

            # 2026-12-14: 반영 뒤 취소·철회 글도 내린다 — 이 테스트 대역은 취소 글 0건으로 답한다
            def published_program_titles(self):
                return []

            def mark_cancelled(self, ids):
                return len(ids)

            # 2026-12-27: 반영 뒤 공개 글 분야 재판정 — 이 대역은 분야가 다른 글 0건으로 답한다
            def published_program_meta(self):
                return []

            def patch_program(self, program_id, fields, *, content_hash):
                return True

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

    def test_indexnow_skips_rows_not_public_yet(self):
        # 새 글은 pending 으로 들어간다 — 공개 전 주소를 검색 엔진에 알리면 안 된다
        row = self._row()
        for status, expected in (("pending", []), ("published", [row["id"]])):
            db = self._db([])
            db.program_states = lambda ids=None, status=status: [{"id": row["id"], "status": status}]
            with tempfile.TemporaryDirectory() as tmp:
                path = pathlib.Path(tmp) / "refined.json"
                path.write_text(json.dumps([row], ensure_ascii=False), encoding="utf-8")
                with (
                    mock.patch("edu_data.cli.Supabase.from_env", return_value=db),
                    mock.patch("edu_data.cli.notify_indexnow") as notify,
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    cli.main(["apply-refined", "--in", str(path)])
            self.assertEqual([item["id"] for item in notify.call_args.args[0]], expected)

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


class RefreshTest(unittest.TestCase):
    """이미 공개된 글 다시 읽기 — 게시판 3쪽에 있는 글도 찾아 새 해설을 만든다(2026-12-06).

    매일 수집은 1쪽만 본다. 지침을 제대로 못 읽은 옛 글이 1쪽에서 밀려나면 규칙을 고쳐도
    영원히 실무 체크포인트가 비어 있어, 게시판을 거슬러 올라가 다시 읽는 명령을 두었다.
    """

    class Entry:
        def __init__(self, ntt_sn, title):
            self.ntt_sn = ntt_sn
            self.title = title
            self.posted_at = "2025-10-01"
            self.views = 0
            self.author = ""

    class FakeBoard:
        source = type("Source", (), {"label": "부산 인사e-커뮤니티 자료실(복무)"})()

        def __init__(self):
            self.pages = []

        def entries(self, page: int):
            self.pages.append(page)
            if page == 1:
                return [RefreshTest.Entry("2000", "새 글")]
            if page == 2:
                return [RefreshTest.Entry("1999", "지난 글")]
            if page == 3:
                return [RefreshTest.Entry("1180537", "유연근무제 운영지침")]
            return []

        def detail(self, ntt_sn):
            return {
                "title": "유연근무제 운영지침",
                "body_text": "Ⅱ. 신청 및 승인\n❍ 신청시기: 당일까지 신청\n❍ 신청방법: 시차출퇴근형 신청서 내부결재\n❍ 승인: 부서장은 지장이 없는 한 승인",
                "attachments": [],
            }

        def to_program(self, entry, detail=None):
            detail = detail or {}
            return NormalizedProgram(
                source_id=entry.ntt_sn,
                source="pen_hr",
                name=detail.get("title") or entry.title,
                url=f"https://www.pen.go.kr/x?nttSn={entry.ntt_sn}",
                practice_text=detail.get("body_text") or "",
                posted_at=entry.posted_at,
            )

    def test_finds_post_on_later_page_and_builds_practice(self):
        board = self.FakeBoard()
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "refresh.json"
            with mock.patch("edu_data.cli.adapter", return_value=board):
                with contextlib.redirect_stdout(io.StringIO()):
                    code = cli.main(["refresh", "--ids", "pen_hr:1180537", "--pages", "4", "--out", str(out)])
            self.assertEqual(code, 0)
            self.assertEqual(board.pages[:3], [1, 2, 3], "찾을 때까지 쪽을 넘긴다")
            rows = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual([row["source_id"] for row in rows], ["1180537"])
            practice = (rows[0].get("guide") or {}).get("practice") or {}
            self.assertGreaterEqual(len(practice.get("steps") or []), 2)

    def test_bad_ids_format_is_refused(self):
        with self.assertRaises(SystemExit):
            cli.main(["refresh", "--ids", "1180537"])
