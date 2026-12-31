"""2026-12-31 점검 — 교원모아 파이프라인 수정 (보류 3건 무한 보류 정리).

* 이미 공개된 AI 해설 글(cbe_labor:1581361 · goegn_help:1413770)이 매일 재수집분에서 같은
  '자료형인데 적용대상·적용기간이 모두 비어 있음' 사유로 보류(rejected)로 잡혔다.
  → 규칙 초안이 기준에 못 미쳐도 이미 공개된 AI 해설 글은 덮지도, 보류로 세지도 않는다(kept_ai).
* 새 자료형 글(pen_welfare:1162036 '2026년 맞춤형복지 단체보험 청구')은 규칙이 who/when 을
  못 찾아 DB 에 저장되지도 못한 채 영영 보류였다(그래서 AI 대기열에도 못 올랐다).
  → 같은 사유 하나로만 게이트에 걸린 새 자료형 글은 status='pending' 으로 저장해 AI 대기열로 넘긴다
    (공개 아님 — AI 해설이 공개 검사를 통과해야 published). 과도한 완화를 막는 가드는 quality.material_for_ai.
* 그 글의 첨부 PDF 는 워터마크 한 줄이 22번 반복된 것이었다 — AI 원문(source_text)이 그 글자를
  '원문' 으로 쓰면 게시판 본문(접수처·청구 방법·연락처)을 못 읽는다 → 반복뿐인 첨부는 내용 없는 첨부로 본다.
"""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import ai_refine, pipeline, quality, refine  # noqa: E402

WATERMARK = "\n".join(["특종보험2팀/이유희/841022B6"] * 22)
PEN_BODY = (
    "2026년 맞춤형복지 단체보험 청구 방법을 붙임과 같이 안내드리니, 보험 청구 시 활용하시기 바랍니다.\n"
    "- 대표보험사: 삼성화재\n"
    "- 문의처: ☎(콜센터) 1588-5114, (보상상담) 1600-0566\n"
    "- 보험금 청구: 우편접수 또는 삼성화재 홈페이지 및 모바일앱(Monimo)\n"
    "- 주소: 서울시 영등포구 영등포로 5길 19, 동아프라임밸리 504호, 삼성화재 보험접수팀\n"
    "붙임 단체보험 청구 안내\n"
    "- 맞춤형복지(공무원연금공단) 홈페이지 www.gwp.or.kr > 단체보험 가입내역 > 보험조회(청구)\n"
)


def material_guide(**overrides):
    """규칙 가공이 만든 자료형 초안 — '적용대상·적용기간이 모두 비어 있음' 하나로 게이트에 걸린 모양."""
    guide = {
        "doc_type": "material",
        "headline": "2026년 맞춤형복지 단체보험 청구",
        "quick": {"where": "부산광역시교육청 홈페이지"},
        "quality": {
            "version": 1,
            "ok": False,
            "problems": [quality.MATERIAL_PERIOD_PROBLEM],
            "warnings": [],
            "doc_type": "material",
            "quick_filled": 1,
            "practice": False,
            "attachment_chars": 468,
            "body_chars": 427,
            "made_from": "attachment",
            "checked_at": "2026-12-30T23:46:35+00:00",
        },
    }
    guide.update(overrides)
    return guide


def material_row(row_id="pen_welfare:1162036", **overrides):
    row = {
        "id": row_id,
        "source": "pen_welfare",
        "source_id": "1162036",
        "name": "2026년 맞춤형복지 단체보험 청구",
        "status": "published",
        "content_hash": "h1",
        "attachment_hash": "a1",
        "guide": material_guide(),
    }
    row.update(overrides)
    return row


class MaterialForAiTest(unittest.TestCase):
    """quality.material_for_ai — 게이트에 걸린 새 자료형 글을 AI 대기열로 넘겨도 되는지의 안전 가드."""

    def test_only_the_material_period_problem_passes(self):
        self.assertTrue(quality.material_for_ai(material_guide()))

    def test_other_problems_block_the_handoff(self):
        # 다른 문제가 하나라도 있으면(본문 덤프 등) 예전처럼 보류로 남는다
        problems = [quality.MATERIAL_PERIOD_PROBLEM, "본문에 목차 점선(····)이 남아 있음"]
        guide = material_guide(quality={**material_guide()["quality"], "problems": problems})
        self.assertFalse(quality.material_for_ai(guide))

    def test_unreadable_attachment_blocks_the_handoff(self):
        guide = material_guide(quality={**material_guide()["quality"], "attachment_chars": 120})
        self.assertFalse(quality.material_for_ai(guide))

    def test_notice_is_not_handed(self):
        guide = material_guide(doc_type="notice", quality={**material_guide()["quality"], "doc_type": "notice"})
        self.assertFalse(quality.material_for_ai(guide))

    def test_missing_headline_or_quality_blocks(self):
        self.assertFalse(quality.material_for_ai(material_guide(headline="")))
        self.assertFalse(quality.material_for_ai({"doc_type": "material", "headline": "x"}))
        self.assertFalse(quality.material_for_ai(None))

    def test_check_uses_the_constant_problem(self):
        """quality.check 가 material_for_ai 가 아는 그 사유 문자열을 그대로 쓴다."""
        guide = {
            "doc_type": "material",
            "headline": "유연근무제 운영지침",
            "quick": {"where": "교육청 홈페이지"},
            "quality": {"attachment_chars": 500},
        }
        result = quality.check(guide, attachment_chars=500, body_chars=0)
        self.assertEqual(result["problems"], [quality.MATERIAL_PERIOD_PROBLEM])

    def test_real_shape_from_refine(self):
        """실제 규칙 가공 결과가 이 모양(사유 하나)으로 나온다 — 제목이 자료형이고 who/when 이 빈 지침."""
        text = "□ 목적\n" + "이 지침은 유연근무제 운영에 관한 사항을 정한다. " * 12
        guide = refine.build_guide(
            {
                "source": "pen_welfare",
                "source_id": "1590001",
                "name": "유연근무제 운영지침",
                "attachment_text": text,
                "practice_text": "",
            }
        )
        self.assertEqual(guide["doc_type"], refine.DOC_MATERIAL)
        self.assertFalse(guide["quality"]["ok"])
        self.assertEqual(guide["quality"]["problems"], [quality.MATERIAL_PERIOD_PROBLEM])
        self.assertTrue(quality.material_for_ai(guide), guide["quality"])


class _Db:
    """apply_refined 가 쓰는 만큼만 흉내낸다 — upsert / apply_refined 호출 기록."""

    def __init__(self, states: dict[str, dict] | None = None):
        self.states = states or {}
        self.upserts: list[dict] = []
        self.applied: list[dict] = []

    def program_states(self, ids=None):
        return [
            {"id": key, **value}
            for key, value in self.states.items()
            if ids is None or key in ids
        ]

    def upsert_program(self, payload):
        self.upserts.append(payload)
        return "inserted"

    def apply_refined(self, payload):
        self.applied.append(payload)
        return "applied"

    def program_guide(self, program_id):
        return {"id": program_id, "guide": {}}


class ApplyHoldTest(unittest.TestCase):
    """apply_refined 의 보류 정리 — 이미 공개된 AI 글은 kept_ai, 새 자료형 글은 pending 으로 AI 대기열."""

    def test_published_ai_guide_is_kept_not_rejected(self):
        db = _Db({"cbe_labor:1581361": {"status": "published", "refined_by": "ai", "content_hash": "h1"}})
        row = material_row("cbe_labor:1581361")
        counts = pipeline.apply_refined([row], db)
        self.assertEqual(counts["rejected"], 0, "매일 재수집분이 보류로 잡히지 않는다")
        self.assertEqual(counts["kept_ai"], 1)
        self.assertEqual(counts["queued_ai"], 0)
        self.assertEqual(db.upserts, [], "AI 해설 글을 규칙 초안으로 덮지 않는다")
        self.assertEqual(db.applied, [], "규칙이 정정하지도 않는다")

    def test_new_material_row_is_saved_pending_for_ai_queue(self):
        db = _Db()
        counts = pipeline.apply_refined([material_row()], db)
        self.assertEqual(counts["queued_ai"], 1)
        self.assertEqual(counts["rejected"], 0)
        self.assertEqual(counts["uploaded"], 0, "공개(uploaded) 아님")
        self.assertEqual(len(db.upserts), 1)
        self.assertEqual(db.upserts[0]["status"], "pending", "화면에 안 나오는 pending 으로만 저장")
        self.assertEqual(db.upserts[0]["id"], "pen_welfare:1162036")
        # 규칙 초안(doc_type·headline)을 저장해야 AI 가 읽는 draft 에 글 유형이 남는다
        self.assertEqual(len(db.applied), 1)
        self.assertEqual(db.applied[0]["guide"]["doc_type"], "material")
        self.assertEqual(db.applied[0]["guide"]["headline"], "2026년 맞춤형복지 단체보험 청구")

    def test_pending_material_row_is_not_held_again(self):
        """이미 pending 으로 AI 대기열에 오른 글 — 다시 저장하지 않고 'AI 대기' 로만 센다."""
        db = _Db({"pen_welfare:1162036": {"status": "pending", "refined_by": None, "content_hash": "h1"}})
        counts = pipeline.apply_refined([material_row()], db)
        self.assertEqual(counts["queued_ai"], 1)
        self.assertEqual(counts["rejected"], 0)
        self.assertEqual(db.upserts, [])
        self.assertEqual(db.applied, [])

    def test_skipped_material_row_is_not_held_again(self):
        db = _Db({"pen_welfare:1162036": {"status": "skipped", "refined_by": None, "content_hash": "h1"}})
        counts = pipeline.apply_refined([material_row()], db)
        self.assertEqual(counts["queued_ai"], 1)
        self.assertEqual(counts["rejected"], 0)

    def test_notice_row_with_one_quick_is_still_rejected(self):
        """공고형은 기존 기준 그대로 — 과도한 완화가 아니다(동래학원 pen_job:1188201 같은 글)."""
        guide = {
            "doc_type": "notice",
            "headline": "동래학원 기간제교사 1차 합격자 안내",
            "quick": {"where": "학교 홈페이지"},
            "quality": {
                "ok": False,
                "problems": ["상단 요약이 1칸(누가·얼마·언제·어디서 중 2칸 이상) 이고 실무 절차도 없음"],
                "doc_type": "notice",
                "attachment_chars": 800,
            },
        }
        row = material_row("pen_job:1188201", guide=guide, name="2027학년도 동래학원 기간제교사 채용 1차 합격자 안내")
        held: list[str] = []
        counts = pipeline.apply_refined([row], _Db(), on_hold=lambda r: held.append(str(r["id"])))
        self.assertEqual(counts["rejected"], 1)
        self.assertEqual(counts["queued_ai"], 0)
        self.assertEqual(held, ["pen_job:1188201"], "보류 사유를 로그로 남길 수 있게 on_hold 로 알린다")

    def test_material_with_another_problem_is_still_rejected(self):
        guide = material_guide(quality={**material_guide()["quality"], "problems": [
            quality.MATERIAL_PERIOD_PROBLEM, "본문에 목차 점선(····)이 남아 있음"]})
        db = _Db()
        held: list[str] = []
        counts = pipeline.apply_refined([material_row(guide=guide)], db, on_hold=lambda r: held.append(str(r["id"])))
        self.assertEqual(counts["rejected"], 1)
        self.assertEqual(counts["queued_ai"], 0)
        self.assertEqual(db.upserts, [])
        self.assertEqual(held, ["pen_welfare:1162036"])

    def test_on_hold_not_called_for_kept_or_handed_rows(self):
        db = _Db({"cbe_labor:1581361": {"status": "published", "refined_by": "ai", "content_hash": "h1"}})
        db.states["pen_welfare:1162036"] = {"status": "pending", "refined_by": None, "content_hash": "h1"}
        held: list[str] = []
        counts = pipeline.apply_refined(
            [material_row("cbe_labor:1581361"), material_row()], db, on_hold=lambda r: held.append(str(r["id"]))
        )
        self.assertEqual(counts["kept_ai"] + counts["queued_ai"], 2)
        self.assertEqual(held, [], "보류가 아닌 글은 보류 로그에 나오지 않는다")


class AttachmentNoiseTest(unittest.TestCase):
    """첨부 글자가 같은 줄 반복(워터마크)뿐이면 내용 없는 첨부로 보고 게시판 본문을 AI 원문으로 쓴다."""

    def test_watermark_only_attachment_falls_back_to_body(self):
        row = {
            "id": "pen_welfare:1162036",
            "attachment_text": "[(붙임1) 2026년 단체보험 청구 안내.pdf]\n" + WATERMARK,
            "extra": {"body_text": PEN_BODY},
            "attachments": [{"name": "(붙임1) 2026년 단체보험 청구 안내.pdf", "url": "https://www.pen.go.kr/a.pdf"}],
        }
        self.assertTrue(ai_refine._noise_only(row["attachment_text"]))
        self.assertEqual(ai_refine.source_text(row), PEN_BODY, "본문(접수처·청구 방법)이 AI 원문이 된다")
        # 예전에는 워터마크 글자(50자 이상)가 원문이었다
        self.assertGreater(len(row["attachment_text"]), 200)

    def test_real_attachment_is_still_used(self):
        text = "[(공고문.hwp)]\n" + "\n".join(f"{i}. 신청 서류 {i}번 항목을 준비합니다." for i in range(1, 9))
        row = {"attachment_text": text, "extra": {"body_text": PEN_BODY}}
        self.assertFalse(ai_refine._noise_only(text))
        self.assertEqual(ai_refine.source_text(row), text)

    def test_short_repeated_watermark_is_not_treated_as_noise(self):
        # 5줄 미만 — 실수로 짧은 메모 첨부를 버리지 않는다
        self.assertFalse(ai_refine._noise_only("\n".join(["같은 줄"] * 4)))


if __name__ == "__main__":
    unittest.main()
