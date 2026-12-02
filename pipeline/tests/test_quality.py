"""2차 가공 검증·공개 게이트 — 교원모아 규격(누가·얼마·언제·어디서 + 실무 절차)."""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import pipeline, quality, refine  # noqa: E402

BODY = """[(게시용) 2026년 공무원 맞춤형복지제도 운영계획.hwpx]
2026년 공무원 맞춤형 복지제도 운영 계획

3. 적용기간: 2026. 1. 1.~12. 31.
4. 적용 대상
❍ 충청북도교육감 소속 공무원

추진절차
① 재직기간 중 건강검진 완료 ② (붙임3) 내 [서식2] 신청서 및
③ 증빙자료 확인 ④ 점수배정 내부결재
⑤ 시스템 점수 배정
⑥ 복지점수 청구 (영수증 청구는 기관운영자 승인 필요)
⑦ 정산 결과 확인 후 다음 연도 배정

5. 적용 제외
❍ 주 평균 20시간 미만 근무자
❍ 계약기간이 1개월 미만인 자
"""


def program(**overrides):
    base = {
        "source": "cbe_welfare",
        "source_id": "1569968",
        "name": "2026년 공무원 맞춤형복지제도 운영계획",
        "url": "https://cutis.cbe.go.kr/dept-23/na/ntt/selectNttInfo.do?nttSn=1569968&mi=11230",
        "category": "맞춤형복지",
        "region": "충북",
        "provider": "충청북도교육청",
        "summary": "복지점수와 단체보험 기준을 정한 운영계획",
        "posted_at": "2026-03-31",
        "attachments": [{"name": "지침.hwpx", "url": "https://cutis.cbe.go.kr/upload/a.hwpx"}],
        "attachment_text": BODY,
        "practice_text": BODY,
    }
    base.update(overrides)
    return base


class CheckTest(unittest.TestCase):
    def test_read_attachment_with_target_and_procedure_is_publishable(self):
        guide = refine.build_guide(program())
        self.assertTrue(guide["quality"]["ok"], guide["quality"]["problems"])
        self.assertTrue(quality.publishable(guide))
        self.assertTrue(guide["quality"]["practice"])

    def test_no_attachment_is_held_back(self):
        """첨부를 못 읽었으면 공개하지 않는다 — 화면에 '해설 준비 중'만 남는 글을 올리지 않는다."""
        guide = refine.build_guide(program(attachment_text="", practice_text=""))
        self.assertFalse(guide["quality"]["ok"])
        self.assertIn("첨부", quality.pending_reason(guide))

    def test_only_where_is_not_enough(self):
        """'어디서'(기관 홈페이지) 한 칸만 찬 글은 안내가 없다 — 공개하지 않는다.

        이름을 시드(practice_seed.json)에 없는 것으로 둔다 — 시드가 맞는 글은 사람이 확인한 절차가 붙는다.
        """
        guide = refine.build_guide(
            program(
                name="2026년 교직원 학습휴가 운영지침 안내",
                source_id="1580000",
                attachment_text="[(지침.hwpx)]\n" + "안내문입니다. 자세한 내용은 붙임을 보세요. " * 8,
                practice_text="",
            )
        )
        self.assertEqual(guide["quality"]["quick_filled"], 1)
        self.assertFalse(guide["quality"]["ok"])

    def test_missing_quality_is_not_publishable(self):
        self.assertFalse(quality.publishable({"headline": "요약"}))
        self.assertFalse(quality.publishable(None))

    def test_markup_and_long_values_are_problems(self):
        guide = refine.build_guide(program())
        guide["documents"] = ["<b>신청서</b>"]
        self.assertFalse(quality.check(guide)["ok"])
        guide = refine.build_guide(program())
        guide["headline"] = "가" * 200
        self.assertFalse(quality.check(guide)["ok"])

    def test_http_form_is_a_problem(self):
        guide = refine.build_guide(program())
        guide["forms"] = [{"name": "신청서.hwp", "url": "http://cutis.cbe.go.kr/a.hwp"}]
        self.assertFalse(quality.check(guide)["ok"])

    def test_no_forms_is_fine(self):
        guide = refine.build_guide(program(attachments=[]))
        guide.pop("forms", None)
        self.assertNotIn("forms", [problem.split(" ")[0] for problem in guide["quality"]["problems"]])


class ApplyGateTest(unittest.TestCase):
    def test_apply_refuses_rows_without_quality(self):
        rows = [{"id": "cbe_welfare:1", "guide": {"headline": "요약"}}]
        counts = pipeline.apply_refined(rows, None, dry_run=True)
        self.assertEqual(counts["rejected"], 1)
        self.assertEqual(counts["uploaded"], 0)

    def test_apply_takes_validated_rows(self):
        row = pipeline.program_to_row(pipeline.row_to_program(program()), guide=refine.build_guide(program()))
        counts = pipeline.apply_refined([row], None, dry_run=True)
        self.assertEqual(counts["uploaded"], 1)
        self.assertEqual(counts["rejected"], 0)


class _FakeDb:
    """edu_apply_refined / edu_upsert_program 의 반환 코드만 흡사하게 흉내낸다."""

    def __init__(self, *, exists: dict[str, str] | None = None, guides: dict[str, dict] | None = None):
        self.exists = exists or {}
        self.guides = guides or {}
        self.upserts: list[dict] = []
        self.applied: list[dict] = []

    def program_guide(self, program_id):
        return {"id": program_id, "guide": self.guides.get(str(program_id)) or {}}

    def upsert_program(self, payload):
        self.upserts.append(payload)
        self.exists[str(payload.get("id"))] = payload.get("content_hash") or ""
        return "updated"

    def apply_refined(self, payload):
        row_hash = self.exists.get(str(payload.get("id")))
        if row_hash is None:
            return "missing"
        if (payload.get("content_hash") or "") != row_hash:
            return "stale"
        # 본문이 맞으면 해설을 쓴다 — 다음 호출부터는 새 해시로 본다
        self.exists[str(payload.get("id"))] = payload.get("content_hash") or ""
        self.applied.append(payload)
        return "applied"


def _rejected_row(id_="cbe_labor:1581361", *, content_hash="new", chars=8001):
    guide = {
        "headline": "요약",
        "quick": {"where": "교육청 홈페이지"},
        "practice": {"confidence": "none", "steps": []},
        "quality": {"attachment_chars": chars},
    }
    return {"id": id_, "content_hash": content_hash, "attachment_hash": "a1", "guide": guide}


class PublishedCorrectionTest(unittest.TestCase):
    """이미 공개된 글은 검증에 떨어져도 해설(절차)을 정정하고, 새 글은 여전히 막는다."""

    def test_published_row_gets_corrected_explanation(self):
        db = _FakeDb(exists={"cbe_labor:1581361": "new"})
        counts = pipeline.apply_refined([_rejected_row()], db)
        self.assertEqual(counts["rejected"], 1)
        self.assertEqual(counts["corrected"], 1)
        self.assertEqual(counts["uploaded"], 0)
        # 함정 칸도 같이 고친다 — 옛 조문이 programs.pitfalls 와 guide.mistakes 에 남지 않게
        self.assertEqual(db.applied[0]["pitfalls"], [])
        self.assertEqual(db.applied[0]["guide"]["mistakes"], [])
        # 요약·서류 칸은 payload 에 없다(DB 값이 유지된다)
        self.assertNotIn("attachment_summary", db.applied[0])
        self.assertEqual(db.upserts, [])

    def test_unknown_row_is_not_published(self):
        db = _FakeDb()
        counts = pipeline.apply_refined([_rejected_row("goegn_help:1413768")], db)
        self.assertEqual(counts["rejected"], 1)
        self.assertEqual(counts["corrected"], 0)
        self.assertEqual(counts["uploaded"], 0)
        self.assertEqual(db.upserts, [])
        self.assertEqual(db.applied, [])

    def test_changed_body_is_synced_then_corrected(self):
        db = _FakeDb(exists={"goegn_help:1358668": "old"})
        counts = pipeline.apply_refined([_rejected_row("goegn_help:1358668")], db)
        self.assertEqual(counts["corrected"], 1)
        self.assertEqual(len(db.upserts), 1)
        self.assertEqual(db.applied[0]["guide"]["practice"]["confidence"], "none")

    def test_dry_run_writes_nothing(self):
        db = _FakeDb(exists={"cbe_labor:1581361": "new"})
        counts = pipeline.apply_refined([_rejected_row()], db, dry_run=True)
        self.assertEqual(counts["corrected"], 0)
        self.assertEqual(db.applied, [])

    def test_old_procedure_survives_when_new_guide_has_none(self):
        """첨부를 2,500자만 저장해 다시 뽑으면 절차가 빈다 — 그때 옛 절차를 지운 해설로 덮으면 퇴행이다."""
        old = {
            "headline": "옛 해설",
            "practice": {"version": 1, "approvalPath": "school", "steps": [{"n": 1, "action": "신청서 제출"}], "confidence": "high"},
            "mistakes": ["임금은 근속수당을 제외한 통상임금으로 지급한다."],
        }
        db = _FakeDb(exists={"cbe_labor:1581361": "new"}, guides={"cbe_labor:1581361": old})
        counts = pipeline.apply_refined([_rejected_row()], db)
        self.assertEqual(counts["corrected"], 1)
        written = db.applied[0]["guide"]
        self.assertEqual(written["practice"]["steps"][0]["action"], "신청서 제출", "옛 절차는 남는다")
        self.assertEqual(written["mistakes"], [], "함정은 새 결과대로 비운다")
        self.assertEqual(db.applied[0]["pitfalls"], [])

    def test_new_pitfalls_replace_old_ones(self):
        old = {"mistakes": ["(적용 예외) 아래의 경우에는 적용 제외"]}
        db = _FakeDb(exists={"goegn_help:1413768": "new"}, guides={"goegn_help:1413768": old})
        row = _rejected_row("goegn_help:1413768")
        row["pitfalls"] = ["자율항목 복지점수 청구 마감: 2026. 12. 15."]
        pipeline.apply_refined([row], db)
        self.assertEqual(db.applied[0]["pitfalls"], ["자율항목 복지점수 청구 마감: 2026. 12. 15."])
        self.assertEqual(db.applied[0]["guide"]["mistakes"], ["자율항목 복지점수 청구 마감: 2026. 12. 15."])

    def test_guide_built_without_attachment_is_not_written(self):
        # DB 대기열처럼 첨부 본문 없이(0자) 만든 해설은 정정이 아니다 — 공개된 해설을 지우면 안 된다
        db = _FakeDb(exists={"cbe_labor:1581361": "new"})
        counts = pipeline.apply_refined([_rejected_row(chars=0)], db)
        self.assertEqual(counts["rejected"], 1)
        self.assertEqual(counts["corrected"], 0)
        self.assertEqual(db.applied, [])


if __name__ == "__main__":
    unittest.main()


class _FailingDb(_FakeDb):
    """한 글만 DB 호출이 터지는 상황 — 왜 실패했는지 로그로 알 수 있어야 한다."""

    def upsert_program(self, payload):
        raise RuntimeError("HTTP 409 duplicate key")


class ErrorReportTest(unittest.TestCase):
    """반영이 실패한 글은 어느 글의 어느 단계에서 무엇이 났는지 남긴다(조용히 삼키지 않는다)."""

    def test_failed_row_reports_id_stage_and_error(self):
        row = pipeline.program_to_row(pipeline.row_to_program(program()), guide=refine.build_guide(program()))
        seen: list[tuple[str, str, Exception]] = []
        counts = pipeline.apply_refined(
            [row], _FailingDb(), on_error=lambda row_id, stage, error: seen.append((row_id, stage, error))
        )
        self.assertEqual(counts["errors"], 1)
        self.assertEqual(counts["uploaded"], 0)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][0], row["id"])
        self.assertEqual(seen[0][1], "반영")
        self.assertIn("409", str(seen[0][2]))

    def test_on_error_is_optional(self):
        row = pipeline.program_to_row(pipeline.row_to_program(program()), guide=refine.build_guide(program()))
        counts = pipeline.apply_refined([row], _FailingDb())
        self.assertEqual(counts["errors"], 1)
