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

    def program_states(self, ids=None):
        return [
            {"id": key, "status": "published", "content_hash": value, "refined_by": (self.guides.get(key) or {}).get("refined_by")}
            for key, value in self.exists.items()
            if ids is None or key in ids
        ]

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


class MaterialGateTest(unittest.TestCase):
    """자료형(지침·자료·서식) 게이트 — 적용대상 또는 적용기간 한 칸이면 공개한다 (2026-12-05).

    공고형 기준(4칸 중 2칸 + 실무 절차)만 있으면 적용대상·적용기간만 적힌 지침은 영영 공개되지 않는다.
    """

    def _guide(self, name, text, **overrides):
        base = program(name=name, source_id="1590001", attachment_text=text, practice_text="")
        base.update(overrides)
        return refine.build_guide(base)

    def test_material_with_target_and_period_publishes(self):
        text = (
            "부산광역시교육감 소속 지방공무원 유연근무제 운영지침(2025 개정)\n"
            "□ 적용대상\n◦ 부산광역시교육감 소속 지방공무원\n"
            "□ 기본방침\n◦ 근무시간은 주 40시간을 기준으로 한다. 업무에 지장이 없는 범위에서 유연근무를 허용한다.\n"
            + "◦ 유연근무제는 근로자의 신청에 따라 운영하되, 기관의 업무 사정을 고려하여 승인 여부를 결정한다. " * 3
        )
        guide = self._guide(
            "부산광역시교육감 소속 지방공무원 유연근무제 운영지침(2025 개정)", text, provider=""
        )
        self.assertEqual(guide["doc_type"], refine.DOC_MATERIAL)
        self.assertTrue(guide["quality"]["ok"], guide["quality"]["problems"])
        self.assertEqual(guide["quality"]["quick_filled"], 1, "공고형 기준으로는 데이터가 부족한 글이다")
        # 실무 절차가 없으면 빈 절차 칸을 만들지 않고 원문 핵심 요약 모드로 보여 준다
        self.assertEqual(guide.get("summary_mode"), "source")

    def test_material_without_target_or_period_is_held(self):
        text = "□ 목적\n" + "이 지침은 유연근무제 운영에 관한 사항을 정한다. " * 12
        guide = self._guide("유연근무제 운영지침", text)
        self.assertEqual(guide["doc_type"], refine.DOC_MATERIAL)
        self.assertFalse(guide["quality"]["ok"])
        self.assertIn("적용대상", quality.pending_reason(guide))

    def test_notice_still_needs_two_quick(self):
        """공고형은 기존 기준 그대로 — '어디서' 한 칸만 찬 공고는 공개하지 않는다."""
        text = "[(공고문.hwpx)]\n2026년 나눔 장학금 모집 공고\n" + "자세한 내용은 붙임 공고문을 참고하세요. " * 10
        guide = self._guide("2026년 나눔 장학금 모집 공고", text)
        self.assertEqual(guide["doc_type"], refine.DOC_NOTICE)
        self.assertFalse(guide["quality"]["ok"])

    def test_material_deadline_counts_as_period(self):
        """적용기간은 없어도 지침에 '청구 마감' 날짜가 있으면 기간 근거가 있다."""
        text = (
            "□ 적용대상\n◦ 충청북도교육감 소속 공무원\n"
            "□ 복지점수 청구\n◦ 청구 마감: 2026. 12. 15.\n"
            + "◦ 복지점수는 매년 1회 배정되며, 배정된 점수는 해당 연도에 모두 사용하는 것을 원칙으로 한다. " * 3
        )
        guide = self._guide("2026년 공무원 맞춤형복지제도 업무처리 지침", text)
        self.assertEqual(guide.get("deadline", {}).get("date"), "2026-12-15")
        self.assertTrue(guide["quality"]["ok"], guide["quality"]["problems"])

    def test_form_doc_is_material_gate(self):
        text = "□ 작성 요령\n" + "신청서는 인적사항과 신청 항목을 빠짐없이 적어 제출합니다. " * 10
        guide = self._guide("2026년 맞춤형복지 신청서 서식", text)
        self.assertEqual(guide["doc_type"], refine.DOC_FORM)
        # 적용대상·기간도 없으면 서식이라고 해도 공개하지 않는다 — 껍데기만 있는 글
        self.assertFalse(guide["quality"]["ok"])


class DeadlineTest(unittest.TestCase):
    """지침에 적힌 명시적 마감일 — '상시 신청 가능'으로 뭉개지지 않게 한다 (2026-12-05)."""

    def test_label_with_date_is_read(self):
        found = refine._explicit_deadline("복지점수 청구 마감: 2026. 12. 15.")
        self.assertEqual(found["date"], "2026-12-15")
        self.assertIn("청구", found["label"])

    def test_table_row_is_read(self):
        found = refine._explicit_deadline("| 복지점수 청구 | 2026. 12. 15. |")
        self.assertEqual(found["date"], "2026-12-15")

    def test_range_is_not_a_deadline(self):
        self.assertIsNone(refine._explicit_deadline("적용기간: 2026. 1. 1. ~ 2026. 12. 31."))

    def test_plain_notice_line_is_not_a_deadline(self):
        self.assertIsNone(refine._explicit_deadline("일시: 2026년 11월 30일 월요일 13:30 ~ 16:30"))
        self.assertIsNone(refine._explicit_deadline("회의 결과를 2026. 12. 1. 게시합니다."))


class DocKindTest(unittest.TestCase):
    def test_title_wins(self):
        self.assertEqual(refine.doc_kind("2026년 단체협약 해설 및 이행계획"), refine.DOC_MATERIAL)
        self.assertEqual(refine.doc_kind("2026년 교육공무직원 채용 공고"), refine.DOC_NOTICE)
        self.assertEqual(refine.doc_kind("2026년 맞춤형복지 신청서 서식"), refine.DOC_FORM)

    def test_body_fallback(self):
        body = "□ 적용대상\n◦ 소속 공무원\n□ 적용기간\n◦ 2026. 1. 1. ~ 12. 31."
        self.assertEqual(refine.doc_kind("2026년 안내", body), refine.DOC_MATERIAL)
        self.assertEqual(refine.doc_kind("2026년 안내", "신청기간: 2026. 3. 1. ~ 3. 31."), refine.DOC_NOTICE)


class BodyDumpGuardTest(unittest.TestCase):
    """첨부 원문 덤프 가드 — 한 문단 800자·목차 점선·쪽 번호·파일명 머리 (2026-12-05)."""

    def test_clean_body_has_no_problem(self):
        html = "<h3>적용 대상</h3><p>충청북도교육감 소속 공무원</p><p>1,000점을 배정합니다.</p>"
        self.assertEqual(quality.body_problems(html), [])

    def test_long_paragraph_is_a_dump(self):
        html = "<p>" + ("아주 긴 문장입니다. " * 200) + "</p>"
        problems = quality.body_problems(html)
        self.assertTrue(any("한 문단" in problem for problem in problems), problems)

    def test_toc_dots_page_number_and_file_name(self):
        html = "<p>Ⅰ. 적용 대상 ······························· 1</p><p>- 12 -</p><p>[지침.hwp]</p>"
        problems = quality.body_problems(html)
        self.assertTrue(any("목차 점선" in problem for problem in problems), problems)
        self.assertTrue(any("쪽 번호" in problem for problem in problems), problems)
        self.assertTrue(any("파일명" in problem for problem in problems), problems)

    def test_gate_blocks_row_built_from_attachment_dump(self):
        """첨부에서 만든 본문이 덤프 모양이면 공개하지 않는다 — guide 만 봐서는 통과하던 글."""
        item = pipeline.row_to_program(program(attachment_text=BODY))
        item.extra = {**item.extra, "body_text": "붙임 참고"}
        guide = refine.build_guide(item.to_dict())
        row = pipeline.program_to_row(item, guide=guide)
        self.assertTrue(row["guide"]["quality"]["body_checked"])
        self.assertEqual(quality.body_problems(row["content_html"]), [], "표시용 정리본은 덤프가 아니다")


class NoticeBodyGateTest(unittest.TestCase):
    """첨부 없는 본문형 공고 — 게시판 본문만으로 공개한다 (2026-12-13).

    남문초 시간강사 공고(pen_job:1186295)는 첨부 0자·본문 네 줄(자격·분야·기간·연락처)이 전부라
    `MIN_ATTACHMENT_CHARS=200` 에 걸려 영구 404 였다. 사람에게는 쓸모 있는 공고다.
    """

    BODY = (
        "남문초등학교 5학년 시간강사 채용 안내\n"
        "1. 소지자격: 초등 정교사 자격증(65세 미만)\n"
        "2. 채용분야: 5학년 담임\n"
        "3. 기간: 2026.12.14.~12.18.(5일간)(15일부터도 가능)\n"
        "4. 연락처: 051-550-0501(상시 연락 가능)"
    )

    def _row(self, body=BODY, **overrides):
        base = program(
            name="남문초등학교 5학년 시간강사 채용",
            source="pen_job",
            source_id="1186295",
            category="기간제·공무직",
            summary="",
            url="https://www.pen.go.kr/main/na/ntt/selectNttInfo.do?mi=30367&bbsId=2364&nttSn=1186295",
            provider="부산광역시교육청",
            agency="부산광역시교육청",
            region="부산",
            apply_start="2026-12-14",
            apply_end="2026-12-18",
            deadline="2026-12-18",
            attachments=[],
            attachment_text="",
            practice_text="",
            **overrides,
        )
        base["extra"] = {**(base.get("extra") or {}), "body_text": body}
        return pipeline.program_to_row(pipeline.row_to_program(base), guide=refine.build_guide(base))

    def test_notice_with_body_only_is_publishable(self):
        row = self._row()
        self.assertGreaterEqual(row["guide"]["quality"]["body_chars"], quality.MIN_BODY_CHARS)
        self.assertTrue(row["guide"]["quality"]["ok"], row["guide"]["quality"]["problems"])
        self.assertEqual(row["guide"]["quality"]["made_from"], "body")
        # 본문이 화면에도 올라간다 — 제목 한 줄만 남지 않게
        self.assertIn("초등 정교사 자격증", row["content_html"])

    def test_short_body_is_still_held(self):
        row = self._row(body="시간강사 채용 안내\n1. 기간: 12.14.~12.18.")
        self.assertFalse(row["guide"]["quality"]["ok"])
        self.assertIn("첨부", quality.pending_reason(row["guide"]))

    def test_body_exception_is_only_for_notice(self):
        """지침·자료형은 본문만으로 통과하지 않는다 — 첨부(원문 문서)를 읽어야 하는 글이다."""
        guide = {
            "doc_type": quality.DOC_MATERIAL,
            "headline": "유연근무제 운영지침",
            "quick": {"who": "부산광역시교육감 소속 지방공무원", "when": "2026.1.1.~12.31."},
        }
        self.assertFalse(quality.check(guide, attachment_chars=0, body_chars=500)["ok"])
        guide["doc_type"] = quality.DOC_NOTICE
        self.assertTrue(quality.check(guide, attachment_chars=0, body_chars=500)["ok"])
