"""은퇴한 수집 소스 정리 — 소스 목록에서 빠진 소스의 공개 글을 비공개(status='retired')로 내린다.

왜 이 규칙이 있나: `goe_press`(경기 보도자료)를 수집기에서 뺐는데도, 이미 공개된 1건
(`/post/goe-press-2383555`)이 홈·`/open`·`/latest` 에 그대로 남았다(2026-12-05).
소스를 뺄 때 그 소스의 기존 글까지 같이 내려가야 한다 — 단, 판단 기준은 '오늘 수집 0건'이
아니라 **소스 레지스트리**다. 게시판이 잠깐 죽어 0건인 날 기존 글까지 내려가면 안 된다.
"""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import pipeline  # noqa: E402
from edu_data.supabase import Supabase  # noqa: E402

# 실제 활성 소스와 같은 규모(12개) — 가드①(최소 5개)에 걸리지 않는다
ACTIVE = (
    "cbe_welfare", "cbe_labor", "gew_welfare", "pen_welfare", "ice_labor", "pen_hr",
    "goegn_help", "gne_biz", "sen_welfare", "jje_hr", "pen_job", "gne_job",
)


def row(source: str, source_id: str, status: str = "published") -> dict:
    return {"id": f"{source}-{source_id}", "source": source, "source_id": source_id, "slug": f"{source}-{source_id}", "status": status}


# 2026-12-27 사용자 결정: jbe_budget 은 은퇴하되 기존 공개 글 1건은 그대로 보존한다
JBE_PRESERVED = {
    "id": "jbe_budget:1140057",
    "source": "jbe_budget",
    "source_id": "1140057",
    "slug": "jbe-budget-1140057",
    "status": "published",
}


class FakeDb:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows
        self.retired: list[list[str]] = []

    def visible_program_sources(self) -> list[dict]:
        return list(self.rows)

    def retire_programs(self, ids: list[str]) -> int:
        self.retired.append(list(ids))
        return len(ids)


class OrphanRowsTest(unittest.TestCase):
    def test_only_sources_missing_from_registry(self):
        rows = [row("goe_press", "2383555"), row("gne_biz", "1"), row("cbe_welfare", "2")]
        picked = pipeline.orphan_rows(rows, ACTIVE)
        self.assertEqual([r["source"] for r in picked], ["goe_press"])

    def test_active_source_with_no_collected_rows_is_not_orphan(self):
        """오늘 수집이 0건인 활성 소스(게시판 장애)의 기존 글은 그대로 둔다."""
        rows = [row("pen_hr", "9"), row("goe_press", "2383555")]
        self.assertEqual([r["source"] for r in pipeline.orphan_rows(rows, ACTIVE)], ["goe_press"])

    def test_preserved_id_is_not_orphan(self):
        """2026-12-27: 은퇴한 jbe_budget 이라도 공개 글 1건(jbe_budget:1140057)은 보존한다."""
        rows = [JBE_PRESERVED, {"id": "jbe_budget:9999999", "source": "jbe_budget"}]
        picked = pipeline.orphan_rows(rows, ACTIVE)
        self.assertEqual([r["id"] for r in picked], ["jbe_budget:9999999"], "보존 목록 밖의 같은 소스 글은 내린다")


class RetireOrphanSourcesTest(unittest.TestCase):
    def test_retires_only_orphan_rows_and_reports_sources(self):
        db = FakeDb([row("goe_press", "2383555"), row("gne_biz", "1"), row("cbe_welfare", "2")])
        result = pipeline.retire_orphan_sources(db, active=ACTIVE)
        self.assertEqual(result["retired"], 1)
        self.assertEqual(result["sources"], {"goe_press": 1})
        self.assertIsNone(result["skipped"])
        self.assertEqual(db.retired, [["goe_press-2383555"]], "은퇴 소스 1건만 내린다")

    def test_nothing_to_do_when_all_sources_active(self):
        db = FakeDb([row("gne_biz", "1")])
        result = pipeline.retire_orphan_sources(db, active=ACTIVE)
        self.assertEqual(result["retired"], 0)
        self.assertEqual(db.retired, [])

    def test_preserved_jbe_budget_post_stays_published(self):
        """jbe_budget 은퇴 뒤에도 보존 목록의 공개 글 1건은 내리지 않는다(2026-12-27)."""
        db = FakeDb([JBE_PRESERVED, row("gne_biz", "1")])
        result = pipeline.retire_orphan_sources(db, active=ACTIVE)
        self.assertEqual(result["retired"], 0)
        self.assertEqual(result["sources"], {})
        self.assertEqual(result["preserved"], ["jbe_budget:1140057"])
        self.assertEqual(db.retired, [], "보존 글은 retired 로 내리지 않는다")

    def test_other_orphans_still_retired_while_preserved_stays(self):
        db = FakeDb([JBE_PRESERVED, row("goe_press", "2383555")])
        result = pipeline.retire_orphan_sources(db, active=ACTIVE)
        self.assertEqual(result["retired"], 1)
        self.assertEqual(result["sources"], {"goe_press": 1})
        self.assertEqual(db.retired, [["goe_press-2383555"]], "보존 글은 빼고 나머지 은퇴 소스 글만 내린다")
        self.assertEqual(result["preserved"], ["jbe_budget:1140057"])

    def test_dry_run_does_not_patch(self):
        db = FakeDb([row("goe_press", "2383555")])
        result = pipeline.retire_orphan_sources(db, active=ACTIVE, dry_run=True)
        self.assertEqual(result["retired"], 1, "드라이런이면 내릴 건수를 보여 준다")
        self.assertEqual(result["skipped"], "dry-run")
        self.assertEqual(db.retired, [], "드라이런이면 PATCH 를 안 보낸다")

    def test_guard_skips_when_registry_looks_broken(self):
        db = FakeDb([row("goe_press", "1"), row("whatever", "2")])
        result = pipeline.retire_orphan_sources(db, active=["cbe_welfare"])
        self.assertEqual(result["retired"], 0)
        self.assertIn("활성 소스", result["skipped"] or "")
        self.assertEqual(db.retired, [], "레지스트리가 비면 한 건도 내리지 않는다")

    def test_guard_skips_mass_retirement_without_force(self):
        """공개 글의 절반을 넘게 한 번에 내려가면 사람이 한 번 본다."""
        rows = [row("old_a", str(i)) for i in range(6)] + [row("gne_biz", "ok")]
        db = FakeDb(rows)
        result = pipeline.retire_orphan_sources(db, active=ACTIVE)
        self.assertEqual(result["retired"], 0)
        self.assertIn("건너뜁니다", result["skipped"] or "")
        self.assertEqual(db.retired, [])

        forced = FakeDb(rows)
        result = pipeline.retire_orphan_sources(forced, active=ACTIVE, force=True)
        self.assertEqual(result["retired"], 6)
        self.assertEqual(len(forced.retired[0]), 6)


class SupabaseRetireTest(unittest.TestCase):
    def _fake(self, rows: list[dict]):
        calls: list[tuple[str, str, dict, str | None]] = []

        class Fake(Supabase):
            def __init__(self) -> None:
                super().__init__("https://example.supabase.co", "service-key")

            def _request(self, method, path, payload=None, *, prefer=None):  # type: ignore[override]
                calls.append((method, path, payload or {}, prefer))
                if method == "GET":
                    return rows
                if method == "PATCH":
                    # PATCH 는 실제로 바뀐 행을 돌려준다 — id 개수만큼 돌려준다
                    inside = path.split("id=in.(", 1)[-1].split(")", 1)[0]
                    return [{"id": value} for value in inside.split(",") if value]
                return None

        return Fake(), calls

    def test_visible_sources_reads_only_public_and_draft(self):
        db, calls = self._fake([{"id": "goe-press-2383555", "source": "goe_press"}])
        rows = db.visible_program_sources()
        self.assertEqual(rows[0]["source"], "goe_press")
        method, path, _, _ = calls[0]
        self.assertEqual(method, "GET")
        self.assertIn("status=in.(published,draft)", path)
        self.assertIn("deleted_at=is.null", path)
        self.assertIn("select=id,source,slug,status", path)

    def test_retire_patches_status_by_id(self):
        db, calls = self._fake([{"id": "x"}])
        self.assertEqual(db.retire_programs(["goe-press-2383555", "b-2"]), 2)
        method, path, payload, prefer = calls[0]
        self.assertEqual(method, "PATCH")
        self.assertIn("edu_programs?id=in.(goe-press-2383555,b-2)", path)
        self.assertEqual(payload, {"status": "retired"})
        self.assertEqual(prefer, "return=representation")

    def test_retire_chunks_large_batches(self):
        db, calls = self._fake([{"id": "x"}])
        db.retire_programs([f"id-{i}" for i in range(250)], chunk=100)
        self.assertEqual([c[0] for c in calls], ["PATCH", "PATCH", "PATCH"], "100건씩 나눠 보낸다")

    def test_retire_without_ids_does_nothing(self):
        db, calls = self._fake([])
        self.assertEqual(db.retire_programs([]), 0)
        self.assertEqual(calls, [])


class RegistryWiringTest(unittest.TestCase):
    def test_goe_press_is_gone_from_the_registry(self):
        """보도자료 소스가 레지스트리에 다시 들어오면 기존 글이 되살아난다 — 그 상태를 고정한다."""
        from edu_data.sources import SOURCES, active_codes

        self.assertNotIn("goe_press", SOURCES)
        self.assertEqual(set(active_codes()), set(SOURCES))
        self.assertGreaterEqual(len(active_codes()), pipeline.RETIRE_MIN_ACTIVE)

    def test_jbe_budget_is_gone_from_the_registry(self):
        """2026-12-27: 전북 재무과(jbe_budget)는 21일 연속 실패·성공 기록 없음으로 은퇴 — 13곳 → 12곳."""
        from edu_data.sources import SOURCES, active_codes

        self.assertNotIn("jbe_budget", SOURCES)
        self.assertEqual(len(active_codes()), 12)
        self.assertEqual(set(active_codes()), set(SOURCES))

    def test_jbe_budget_preserve_list(self):
        """jbe_budget 은 은퇴해도 기존 공개 글 1건(jbe_budget:1140057)은 보존 목록으로 남긴다."""
        self.assertEqual(pipeline.RETIRE_PRESERVE_IDS, frozenset({"jbe_budget:1140057"}))


class RetireSqlTest(unittest.TestCase):
    def test_jbe_retire_sql_only_cleans_status_row(self):
        """은퇴한 jbe_budget 의 상태 행 삭제만 — 공개 글 1건(jbe_budget:1140057)은 내리지 않는다."""
        sql = (
            pathlib.Path(__file__).resolve().parents[1]
            / "tools"
            / "fix_1227_edu_retire_jbe_budget.sql"
        ).read_text(encoding="utf-8")
        self.assertIn("delete from public.edu_source_status", sql)
        self.assertIn("where source = 'jbe_budget'", sql)
        statements = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
        self.assertNotIn("update public.edu_programs", statements, "기존 공개 글은 유지한다")
        self.assertNotIn("set status = 'retired'", statements)
        self.assertIn("begin;", sql)
        self.assertIn("commit;", sql)


if __name__ == "__main__":
    unittest.main()
