"""2026-12-27 점검 — pen_job:1185851 분야 오분류·마감일 누락 수정: "N월 N일 …까지" 기간 파서 · 공개 글 분야 재판정.

* 라이브 /api/programs: 카테고리 "제휴·생활" · 마감일 없음. 제목·요약은 "원서는 12월 11일 13시까지".
  parse_application_period 는 구간(~)만 읽어 이 꼴을 (None, None) 으로 돌려줬다.
* classify(제목)은 지금 '기간제·공무직' 을 돌려주지만, 저장 행은 12-09 개선 전에 들어온 낡은 분야다.
  공개 글 제목으로 classify() 를 다시 판정해 다르면 category 만 고치는 reclassify_published 를 둔다.
* 즉시 교정용 SQL: pipeline/tools/fix_1227_edu_1185851.sql (멱등, 운영자가 실행).
"""

from __future__ import annotations

import contextlib
import io
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import cli, normalize, pipeline  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]

TITLE_1185851 = "금성고 2027 기간제교사 8명 — 국어·수학·영어 등 7개 과목, 12월 11일 13시 마감"
SUMMARY_1185851 = (
    "금성고가 2027학년도 기간제교사 8명을 뽑는다. 국어 2명(대체)과 수학·영어·일반사회·물리·화학·전문상담 각 1명이고, "
    "원서는 12월 11일 13시까지, 최종합격 발표는 12월 21일이다. 부산교육청의 제휴·생활 자료이에요."
)


class KoreanSingleDeadlineTest(unittest.TestCase):
    def test_summary_deadline_is_read(self):
        # 1185851 요약 — "원서는 12월 11일 13시까지" (해 없음 → 게시일 2026-12-08 의 해)
        self.assertEqual(
            normalize.parse_application_period(SUMMARY_1185851, posted_at="2026-12-08"), (None, "2026-12-11")
        )

    def test_explicit_year_weekday_time(self):
        self.assertEqual(
            normalize.parse_application_period("원서 접수는 2026년 12월 11일(금) 13:00까지", posted_at="2026-12-20"),
            (None, "2026-12-11"),
        )
        self.assertEqual(normalize.parse_application_period("신청은 12월 11일까지", posted_at="2026-12-08"), (None, "2026-12-11"))

    def test_title_without_apply_label_is_not_period(self):
        self.assertEqual(normalize.parse_application_period(TITLE_1185851, posted_at="2026-12-08"), (None, None))

    def test_other_labels_are_not_application_period(self):
        self.assertEqual(normalize.parse_application_period("계약 기간은 12월 11일까지", posted_at="2026-12-08"), (None, None))
        self.assertEqual(normalize.parse_application_period("면접일은 12월 15일까지", posted_at="2026-12-08"), (None, None))

    def test_invalid_date_is_ignored(self):
        self.assertEqual(normalize.parse_application_period("원서는 13월 40일까지", posted_at="2026-12-08"), (None, None))

    def test_range_still_wins_over_single(self):
        self.assertEqual(
            normalize.parse_application_period("원서 접수 12월 8일 ~ 12월 11일 13시", posted_at="2026-12-08"),
            ("2026-12-08", "2026-12-11"),
        )

    def test_classify_title_is_contract_category(self):
        self.assertEqual(normalize.classify(TITLE_1185851, SUMMARY_1185851, default="제휴·생활"), "기간제·공무직")


class FakeMetaDb:
    def __init__(self, rows: list[dict]):
        self.rows = rows
        self.patched: list[tuple[str, dict, str]] = []

    def published_program_meta(self):
        return self.rows

    def patch_program(self, program_id, fields, *, content_hash):
        self.patched.append((program_id, fields, content_hash))
        return True


def _meta(program_id: str, name: str, category: str) -> dict:
    return {"id": program_id, "name": name, "category": category, "content_hash": "hash-" + program_id}


class ReclassifyPublishedTest(unittest.TestCase):
    def test_stale_published_rows_are_reclassified(self):
        db = FakeMetaDb(
            [
                _meta("pen_job:1185851", TITLE_1185851, "제휴·생활"),
                _meta("pen_job:1187416", "2027년 시민도서관 평생학습프로그램 공개모집", "연수·자격"),
                _meta("goegn_help:1358668", "경기도교육감 소속 교육공무직원(특수운영직군 포함) 복무제도 안내(2025.12.30.)", "기간제·공무직"),
            ]
        )
        result = pipeline.reclassify_published(db)
        self.assertEqual(result["checked"], 3)
        self.assertEqual(result["fixed"], 2)
        self.assertEqual(
            list(result["changed"]),
            [
                ("pen_job:1185851", "제휴·생활", "기간제·공무직"),
                ("goegn_help:1358668", "기간제·공무직", "복무·휴가"),
            ],
        )
        # 제목에 근거가 없는 1187416 은 그대로 — 요약의 '강사' 1점으로 뒤집지 않는다
        self.assertEqual([item[0] for item in db.patched], ["pen_job:1185851", "goegn_help:1358668"])
        self.assertEqual(db.patched[0][1], {"category": "기간제·공무직"}, "category 칸만 고친다")
        self.assertEqual(db.patched[0][2], "hash-pen_job:1185851", "원문 지문 조건부로만 고친다")

    def test_dry_run_reports_without_writing(self):
        db = FakeMetaDb([_meta("pen_job:1185851", TITLE_1185851, "제휴·생활")])
        result = pipeline.reclassify_published(db, dry_run=True)
        self.assertEqual(result["fixed"], 0)
        self.assertEqual(result["skipped"], "dry-run")
        self.assertEqual(db.patched, [])

    def test_guard_skips_mass_reclassification(self):
        # 6건 중 6건(100%)이 달라지면 규칙을 잘못 건드렸을 수 있다 — 아무것도 쓰지 않는다
        rows = [_meta(f"x:{i}", "기간제교사 채용 공고", "제휴·생활") for i in range(6)]
        db = FakeMetaDb(rows)
        result = pipeline.reclassify_published(db)
        self.assertEqual(result["fixed"], 0)
        self.assertIn("건너뜁", result["skipped"] or "")
        self.assertEqual(db.patched, [])

    def test_reclassify_cli_dry_run(self):
        db = FakeMetaDb([_meta("pen_job:1185851", TITLE_1185851, "제휴·생활")])
        buf = io.StringIO()
        with mock.patch("edu_data.cli.Supabase.from_env", return_value=db), contextlib.redirect_stdout(buf):
            code = cli.main(["reclassify", "--dry-run"])
        self.assertEqual(code, 0)
        out = buf.getvalue()
        self.assertIn("pen_job:1185851", out)
        self.assertIn("제휴·생활 → 기간제·공무직", out)
        self.assertEqual(db.patched, [], "드라이런은 DB 에 쓰지 않는다")


class FixSql1227Test(unittest.TestCase):
    def test_fix_sql_exists_and_is_guarded(self):
        sql = (ROOT / "tools" / "fix_1227_edu_1185851.sql").read_text(encoding="utf-8")
        self.assertIn("'pen_job:1185851'", sql)
        self.assertIn("category    = '기간제·공무직'", sql)
        self.assertIn("apply_start = '2026-12-08'", sql)
        self.assertIn("apply_end   = '2026-12-11'", sql)
        self.assertIn("deadline    = '2026-12-11'", sql)
        self.assertIn("status      = 'expired'", sql)
        self.assertIn("is distinct from '기간제·공무직'", sql)


if __name__ == "__main__":
    unittest.main()
