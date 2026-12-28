"""2026-12-28 점검 — 교원모아 수정 4건.

* daily-collect.yml 자동 배포 판단에 `분야 재판정 N건 정정` 합산(오늘 재판정 2건이 수동 배포로 빠져나갔다).
* goegn_help:1358668 빈 요약 — guide.attachment_summary 에서 파생(normalize.summary_from_guide) ·
  공개 전 빈 요약 가드(ai_refine.apply) · SQL 수정(pipeline/tools/fix_1228_edu_expired_and_summary.sql).
* 마감 13일 지난 채용 2건(pen_job:1185998·1185957) expired SQL + doc_kind 제목 규칙(안내·합의서·회의결과·운영방안).
"""

from __future__ import annotations

import pathlib
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import ai_refine, normalize, pipeline, refine  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = ROOT.parent

NAME_1358668 = "경기도교육감 소속 교육공무직원(특수운영직군 포함) 복무제도 안내(2025.12.30.)"
GUIDE_1358668 = {
    "headline": "경기도교육청 교육공무직원 복무제도 안내 — 연차·병가·휴직·모성보호 한 권 정리(2025.12.30.)",
    "quick": {
        "who": "경기도교육감 소속 교육공무직원과 특수운영직군, 학교·기관 복무 담당자",
        "when": "2025. 12. 30. 기준 자료 — 법령·판례·행정해석이 바뀌면 수정됨",
    },
    "attachment_summary": (
        "경기도교육청 노사협력과가 2025. 12. 30. 펴낸 교육공무직원(특수운영직군 포함) 복무제도 안내다. "
        "복무 관리 개요, 근로일·근로시간, 출장·교육, 휴일, 휴가(연차·특별휴가·병가·공가), 휴직, 모성보호, "
        "일·가정 양립 지원, 특수운영직군 복무, 각종 서식 순으로 구성된다. NEIS 근무상황 신청 방법과 분류, "
        "병가 진단서 제출 기준, 휴직 유형별 연차·근속 인정 여부까지 표로 정리돼 있다."
    ),
}


class DocKindTitle1228Test(unittest.TestCase):
    def test_announce_and_document_words_become_material(self):
        for title in (
            NAME_1358668,
            "2026년 공무원(사립학교 교직원) 맞춤형복지 단체보험 청구 안내",
            "인천광역시교육청-인천광역시교원단체총연합회 2025년 교섭.협의 합의서(2026.3.11.)",
            "2025. 생활임금위원회 회의결과",
            "공공부문 비정규직 채용 사전심사제 운영방안(개정안)",
        ):
            self.assertEqual(refine.doc_kind(title), refine.DOC_MATERIAL, title)

    def test_announce_with_notice_words_stays_notice(self):
        for title in (
            "2026년 교육공무직원 채용 안내",
            "2027년 기간제교원 모집 안내",
            "○○ 지원사업 신청 안내",
            "2026년 ○○ 원서 접수 안내",
        ):
            self.assertEqual(refine.doc_kind(title), refine.DOC_NOTICE, title)

    def test_form_and_body_hints_still_win(self):
        # 서식 글이 먼저 — 안내자료+서식 제목은 지금처럼 서식형
        self.assertEqual(
            refine.doc_kind("2026년 공무원 맞춤형복지 단체보험 청구 안내자료 및 청구서식"), refine.DOC_FORM
        )
        # 본문에 신청기간이 있으면 제목이 "안내"여도 공고형
        self.assertEqual(refine.doc_kind("2026년 안내", "신청기간: 2026. 3. 1. ~ 3. 31."), refine.DOC_NOTICE)
        body = "□ 적용대상\n◦ 소속 공무원\n□ 적용기간\n◦ 2026. 1. 1. ~ 12. 31."
        self.assertEqual(refine.doc_kind("2026년 안내", body), refine.DOC_MATERIAL)


class SummaryFromGuideTest(unittest.TestCase):
    def test_attachment_summary_is_used_as_is(self):
        summary = normalize.summary_from_guide(GUIDE_1358668, title=NAME_1358668)
        self.assertTrue(summary.startswith("경기도교육청 노사협력과가 2025. 12. 30. 펴낸"), summary)
        self.assertEqual(len(summary), 224)
        self.assertEqual(summary, GUIDE_1358668["attachment_summary"])

    def test_headline_and_who_fallback(self):
        guide = {"headline": "복무제도 안내", "quick": {"who": "교육공무직원"}}
        self.assertEqual(normalize.summary_from_guide(guide, title="x"), "복무제도 안내. 대상은 교육공무직원.")

    def test_empty_when_nothing_to_derive(self):
        self.assertEqual(normalize.summary_from_guide(None), "")
        self.assertEqual(normalize.summary_from_guide({}), "")
        self.assertEqual(normalize.summary_from_guide({"quick": {}}), "")

    def test_program_to_row_derives_summary_from_guide(self):
        program = NormalizedProgram(
            source="goegn_help",
            source_id="1358668",
            name=NAME_1358668,
            summary="",
            attachment_text="가" * 300,
        )
        row = pipeline.program_to_row(program, guide=dict(GUIDE_1358668))
        self.assertTrue(row["summary"].startswith("경기도교육청 노사협력과가"), row["summary"])


def _ai_row(program_id: str = "cbe_welfare:1", *, status: str = "pending", guide: dict | None = None) -> dict:
    return {
        "id": program_id,
        "slug": "cbe-welfare-1",
        "status": status,
        "name": "2026년 맞춤형복지 운영계획",
        "content_hash": "h1",
        "attachment_hash": "a1",
        "attachment_text": "가" * 800,
        "summary": "",
        "guide": guide
        if guide is not None
        else {
            "headline": "규칙 초안",
            "quick": {"who": "교원", "when": "12월 15일까지"},
            "quality": {"ok": True, "attachment_chars": 800},
        },
    }


class PartialDb:
    """ai_refine.apply 가 부르는 메서드만 가진 견본 DB."""

    def __init__(self, rows: list[dict]):
        self.rows = {row["id"]: row for row in rows}
        self.applied: list[dict] = []

    def programs_by_ids(self, ids):
        return [dict(self.rows[i]) for i in ids if i in self.rows]

    def apply_refined(self, payload):
        row = self.rows.get(payload["id"])
        if row is None:
            return "missing"
        if payload.get("content_hash") != row.get("content_hash"):
            return "stale"
        row["guide"] = payload["guide"]
        self.applied.append(payload)
        return "applied"

    def patch_program(self, program_id, fields, *, content_hash):
        row = self.rows.get(program_id)
        if row is None or row.get("content_hash") != content_hash:
            return False
        row.update(fields)
        return True


def _ai_item(program_id: str = "cbe_welfare:1", **written) -> dict:
    guide = {"headline": "교원 맞춤형복지 점수는 12월 15일까지 청구해요", "quick": {"who": "교원", "when": "12월 15일까지"}}
    guide.update(written)
    from edu_data import source

    receipts = [part["receipt"] for part in source.parts(program_id, "가" * 800)]
    return {"id": program_id, "content_hash": "h1", "receipts": receipts, "guide": guide}


class PublishSummaryGuardTest(unittest.TestCase):
    def test_item_without_summary_derives_from_guide_attachment_summary(self):
        db = PartialDb([_ai_row()])
        item = _ai_item(attachment_summary=GUIDE_1358668["attachment_summary"])
        report = ai_refine.apply(db, {"items": [item]})
        self.assertEqual(report["published"], ["cbe_welfare:1"], report)
        row = db.rows["cbe_welfare:1"]
        self.assertEqual(row["status"], "published")
        self.assertEqual(row["summary"], GUIDE_1358668["attachment_summary"])

    def test_item_without_summary_falls_back_to_headline(self):
        db = PartialDb([_ai_row()])
        report = ai_refine.apply(db, {"items": [_ai_item()]})
        self.assertEqual(report["published"], ["cbe_welfare:1"], report)
        self.assertTrue(db.rows["cbe_welfare:1"]["summary"].startswith("교원 맞춤형복지 점수는"))

    def test_explicit_item_summary_is_kept(self):
        db = PartialDb([_ai_row()])
        item = {**_ai_item(), "summary": "AI 가 쓴 요약입니다."}
        report = ai_refine.apply(db, {"items": [item]})
        self.assertEqual(report["published"], ["cbe_welfare:1"], report)
        self.assertEqual(db.rows["cbe_welfare:1"]["summary"], "AI 가 쓴 요약입니다.")

    def test_empty_summary_cannot_be_published(self):
        db = PartialDb([_ai_row()])
        item = _ai_item()
        with mock.patch.object(normalize, "summary_from_guide", return_value=""):
            report = ai_refine.apply(db, {"items": [item]})
        self.assertEqual(report["counts"]["rejected"], 1, report)
        self.assertIn("요약", report["rejected"][0]["problems"][0])
        self.assertEqual(db.rows["cbe_welfare:1"]["status"], "pending")
        self.assertEqual(db.applied, [], "가이드도 쓰지 않는다")


class DeployTriggerTest(unittest.TestCase):
    """daily-collect.yml 의 '다시 배포' 판단이 `분야 재판정 N건 정정` 을 합산하는지 — 실제 파이썬 블록을 돌린다."""

    def _counts(self, apply_log: str, tips_log: str) -> list[int]:
        wf = (REPO / ".github" / "workflows" / "daily-collect.yml").read_text(encoding="utf-8")
        marker = "<<'PY'"
        start = wf.index(marker) + len(marker)
        lines = wf[start:].split("\n")
        body: list[str] = []
        for line in lines[1:]:
            if line.strip() == "PY":
                break
            body.append(line)
        code = textwrap.dedent("\n".join(body))
        with tempfile.TemporaryDirectory() as tmp:
            log = pathlib.Path(tmp) / "apply_refined.log"
            tips = pathlib.Path(tmp) / "reviews_apply.log"
            log.write_text(apply_log, encoding="utf-8")
            tips.write_text(tips_log, encoding="utf-8")
            out = subprocess.run(
                [sys.executable, "-c", code, str(log), str(tips)],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        return [int(value) for value in out.split()]

    def test_reclassified_count_triggers_deploy(self):
        # 12-28 실제 apply-refined 로그 모양
        log = (
            "uploaded=16 refined=0 stale=0 missing=0 errors=0 rejected=4 corrected=0 kept_ai=16\n"
            "  은퇴 소스라도 보존 — jbe_budget:1140057\n"
            "분야 재판정 2건 정정\n"
            "  · goegn_help:1358668 — 기간제·공무직 → 복무·휴가\n"
        )
        tips = "inserted=0 updated=0 unchanged=0 rejected=8 errors=0\n"
        dropped, refined, corrected, tips_count, reclassified, total = self._counts(log, tips)
        self.assertEqual((dropped, refined, corrected, tips_count, reclassified, total), (0, 0, 0, 0, 2, 2))

    def test_no_change_stays_zero(self):
        log = "uploaded=16 refined=0 stale=0 missing=0 errors=0 rejected=4 corrected=0 kept_ai=16\n"
        tips = "inserted=0 updated=0 unchanged=0 rejected=8 errors=0\n"
        self.assertEqual(self._counts(log, tips), [0, 0, 0, 0, 0, 0])

    def test_other_signals_still_add_up(self):
        log = "refined=3\ncorrected=1\n마감 지난 자료 8건 내림(status=expired)\n분야 재판정 1건 정정\n"
        tips = "inserted=2 updated=0 unchanged=0 rejected=0 errors=0\n"
        self.assertEqual(self._counts(log, tips), [8, 3, 1, 2, 1, 15])

    def test_workflow_copies_are_identical(self):
        live = (REPO / ".github" / "workflows" / "daily-collect.yml").read_text(encoding="utf-8")
        copy = (REPO / "docs" / "workflows" / "daily-collect.yml").read_text(encoding="utf-8")
        self.assertEqual(live, copy, ".github/workflows 와 docs/workflows 사본이 같아야 한다")


class FixSql1228Test(unittest.TestCase):
    def test_sql_covers_expired_and_summary(self):
        sql = (ROOT / "tools" / "fix_1228_edu_expired_and_summary.sql").read_text(encoding="utf-8")
        for program_id in ("pen_job:1185998", "pen_job:1185957"):
            self.assertIn(program_id, sql)
        self.assertIn("'2026-12-15'", sql)
        self.assertIn("'expired'", sql)
        self.assertIn("goegn_help:1358668", sql)
        self.assertIn("guide->>'attachment_summary'", sql)
        # 제목 규칙 보강으로 자료형이 된 5건의 저장 doc_type 정합
        for program_id in (
            "ice_labor:3363913",
            "cbe_labor:1577436",
            "goegn_help:1413769",
            "gew_welfare:1200264",
        ):
            self.assertIn(program_id, sql)
        self.assertIn("begin;", sql)
        self.assertIn("commit;", sql)


if __name__ == "__main__":
    unittest.main()
