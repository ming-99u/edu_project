"""취소·철회 공고 감지 — 오탐이 나지 않는지 함께 지킨다 (2026-12-14).

여기 케이스는 모두 **실제 교육청 게시판에 흔한 문장**이다.
  - 감지해야 하는 것: 공고 자체를 취소·철회·무기한 연기한 글
  - 감지하면 안 되는 것: 신청·접수 취소 '방법', 합격 취소 '조건', 수수료 같은 '안내'

CI 는 `python -m unittest discover -s tests` 로 돈다 — pytest 로도 그대로 돈다(unittest.TestCase).
"""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import cancel, pipeline  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402


class DetectTitleTest(unittest.TestCase):
    """① 제목 — 이 공고 자체의 취소를 말하는 형태만 잡는다."""

    def test_bracket_cancel(self):
        self.assertTrue(cancel.detect("[취소] 2026학년도 ○○고등학교 기간제교사 채용 공고"))
        self.assertTrue(cancel.detect("(철회) 2027학년도 ○○중학교 시간강사 채용"))

    def test_notice_forms(self):
        self.assertTrue(cancel.detect("2026학년도 ○○고등학교 채용시험 취소 안내"))
        self.assertTrue(cancel.detect("○○교육지원청 기간제교사 모집 공고 철회"))
        self.assertTrue(cancel.detect("2027학년도 ○○고 채용 공고 무기한 연기"))

    def test_recruitment_words_alone_do_not_trigger(self):
        # '채용'·'취소'가 따로 쓰였을 뿐, 이 공고를 취소한다는 말이 아니다
        self.assertIsNone(cancel.detect("2026학년도 ○○고 기간제교사 채용 공고"))
        self.assertIsNone(cancel.detect("응시원서 접수 취소 방법 안내"))
        self.assertIsNone(cancel.detect("채용 취소 수수료 안내"))


class DetectBodyTest(unittest.TestCase):
    """② 본문 — 취소한다고 '서술'하는 형태만 잡는다."""

    def test_statement_is_caught(self):
        self.assertTrue(cancel.detect("2027학년도 ○○고 시간강사 채용", "부득이한 사정으로 채용을 취소합니다."))
        self.assertTrue(cancel.detect("○○고 기간제교사 모집", "본 공고는 취소되었습니다."))
        self.assertTrue(cancel.detect("○○고 방과후 강사 모집", "모집을 철회합니다."))

    def test_instructions_are_not_caught(self):
        body = (
            "1. 응시원서 접수 취소 방법: 접수 취소는 접수 기간 안에만 가능합니다. "
            "2. 취소 수수료는 없습니다. "
            "3. 허위 기재 시 합격 취소. "
            "4. 지원을 취소하고자 하는 경우 담당자에게 연락하세요. "
            "5. 취소 여부는 개별 통보합니다."
        )
        self.assertIsNone(cancel.detect("2027학년도 ○○고 기간제교사 채용 공고", body))

    def test_guide_words_are_masked_but_statement_counts(self):
        # 같은 낱말이 '안내'와 '취소 서술'에 함께 나오면, 서술 쪽만 근거가 된다
        self.assertTrue(cancel.detect("○○고 채용", "접수 취소 방법은 아래와 같습니다. 다만 이번 채용은 취소합니다."))

    def test_period_extension_is_not_cancel(self):
        self.assertIsNone(cancel.detect("○○고 채용 공고", "접수 기간이 12월 20일까지 연기되었습니다."))

    def test_sanction_clause_is_not_cancel(self):
        # 2026-12-21: 동성초 사무직원 재공고(pen_job:1186900)가 이 제재 조항 때문에 마감 처리됐다
        body = (
            "나. 응시원서나 각종 증명서 상의 기재내용이 사실과 다르거나 규정을 위반한 자는 "
            "채용을 정지 또는 무효로 하며, 합격을 취소합니다."
        )
        self.assertIsNone(cancel.detect("2026학년도 ○○초 사무직원 채용 재공고", body))
        self.assertIsNone(cancel.detect("", body))
        self.assertIsNone(cancel.detect("○○고 채용 공고", "부정행위를 한 자는 합격을 취소합니다."))
        self.assertIsNone(cancel.detect("○○고 채용 공고", "허위 기재 시 징계하고 채용을 무효로 합니다."))

    def test_sanction_clause_with_other_verb_forms_is_not_cancel(self):
        # 2027-01-02: 부산가람고 환경실무사 2차(pen_job:1188328) — 1/4 14:00 마감인 살아 있는 공고가
        # 첨부 8항 유의사항 때문에 expired 로 내려갔다. "사실과 다를"의 활용형을 못 가려서다.
        body = (
            "8. 기타 유의사항\n"
            "제출된 서류내용이 사실과 다를 경우 합격 또는 채용이 취소됩니다.\n"
            "제출된 서류는 반환하지 않습니다."
        )
        self.assertIsNone(cancel.detect("2027년 부산가람고등학교 무기계약 환경실무사 채용공고(긴급)", body))
        self.assertIsNone(cancel.detect("○○고 행정실무사 채용", "기재 내용이 사실과 다른 경우 합격 또는 임용이 취소됩니다."))
        self.assertIsNone(cancel.detect("○○고 행정실무사 채용", "서류가 사실과 다르면 합격이나 채용이 취소될 수 있습니다."))
        # "합격 또는 채용이 취소" 문장은 제재 낱말이 없어도 취소로 보지 않는다
        self.assertIsNone(cancel.detect("○○고 채용 공고", "합격 또는 채용이 취소됩니다."))
        # 정말 이 공고를 취소한다고 쓴 글은 여전히 잡는다
        self.assertTrue(cancel.detect("○○고 채용 공고", body + " 부득이한 사정으로 이번 채용을 취소합니다."))

    def test_real_cancel_still_caught_next_to_sanction_clause(self):
        body = (
            "나. 응시원서나 각종 증명서 상의 기재내용이 사실과 다르거나 규정을 위반한 자는 "
            "채용을 정지 또는 무효로 하며, 합격을 취소합니다. "
            "부득이한 사정으로 이번 채용을 취소합니다."
        )
        self.assertTrue(cancel.detect("○○초 사무직원 채용 공고", body))

    def test_empty_input(self):
        self.assertIsNone(cancel.detect("", "", None))
        self.assertFalse(cancel.is_cancelled(None))

    def test_scan_length_is_capped(self):
        # 앞쪽 상한 안에 없는 말은 뒤에 있어도 보지 않는다(첨부 전문은 수십만 자일 수 있다)
        self.assertIsNone(cancel.detect("○○고 채용 공고", "가" * (cancel.MAX_SCAN_CHARS + 100) + " 채용을 취소합니다."))


def program(**kwargs) -> NormalizedProgram:
    base = dict(
        source="pen_job",
        source_id="1186000",
        name="2026학년도 ○○고등학교 기간제교사 채용 공고",
        category="기간제·공무직",
        region="부산",
        summary="기간제교사 1명을 뽑습니다.",
        posted_at="2026-12-14",
    )
    base.update(kwargs)
    return NormalizedProgram(**base)


class PipelineHookTest(unittest.TestCase):
    """③ 파이프라인에 붙은 자리 — 취소 글은 '지금 신청 가능'으로 올리지 않는다."""

    def test_row_status_expired_for_cancelled_title(self):
        row = pipeline.program_to_row(program(name="[취소] 2026학년도 ○○고 기간제교사 채용 공고"))
        self.assertEqual(row["status"], "expired")
        self.assertIn("취소", (row.get("extra") or {}).get("cancel_hint", ""))

    def test_row_status_expired_for_cancelled_body(self):
        row = pipeline.program_to_row(
            program(
                name="2026학년도 ○○고 시간강사 채용",
                summary="시간강사 2명을 뽑습니다.",
                attachment_text="2026학년도 ○○고 시간강사 채용 공고\n부득이한 사정으로 채용을 취소합니다.",
            )
        )
        self.assertEqual(row["status"], "expired")

    def test_sanction_clause_keeps_published(self):
        # 2026-12-21 pen_job:1186900 — 첨부의 제재 조항은 취소가 아니다
        row = pipeline.program_to_row(
            program(
                name="2026학년도 ○○초 사무직원(교육행정 9급) 채용 재공고",
                attachment_text=(
                    "나. 응시원서나 각종 증명서 상의 기재내용이 사실과 다르거나 규정을 위반한 자는 "
                    "채용을 정지 또는 무효로 하며, 합격을 취소합니다."
                ),
            )
        )
        self.assertEqual(row["status"], "published")
        self.assertNotIn("cancel_hint", row.get("extra") or {})

    def test_sanction_clause_dareul_keeps_published(self):
        # 2027-01-02 pen_job:1188328 — "사실과 다를 경우 합격 또는 채용이 취소됩니다"는 제재 조항이다
        row = pipeline.program_to_row(
            program(
                name="2027년 부산가람고등학교 무기계약 환경실무사 채용공고(긴급)",
                attachment_text=(
                    "제출된 서류내용이 사실과 다를 경우 합격 또는 채용이 취소됩니다."
                ),
            )
        )
        self.assertEqual(row["status"], "published")
        self.assertNotIn("cancel_hint", row.get("extra") or {})

    def test_row_status_kept_for_guide_only_text(self):
        # 접수 취소 '방법'이 첨부에 있어도 공고는 그대로 공개다
        row = pipeline.program_to_row(
            program(
                name="2026학년도 ○○고 기간제교사 채용 공고",
                attachment_text="2026학년도 기간제교사 채용\n응시원서 접수 취소 방법: 접수 기간 안에만 가능합니다.",
            )
        )
        self.assertEqual(row["status"], "published")


class FakeDb:
    def __init__(self, rows):
        self.rows = rows
        self.marked = None

    def published_program_titles(self):
        return self.rows

    def mark_cancelled(self, ids):
        self.marked = list(ids)
        return len(ids)


class ExpireCancelledSweepTest(unittest.TestCase):
    """기존 공개 글 중 취소된 것 내리기 — 가드(한 번에 너무 많이)와 드라이런."""

    def test_marks_only_cancelled(self):
        db = FakeDb(
            [
                {"id": "a", "name": "2026학년도 ○○고 채용 공고", "summary": "기간제교사 1명"},
                {"id": "b", "name": "[취소] 2026학년도 ○○고 채용 공고", "summary": "기존 공고를 취소합니다"},
                {"id": "c", "name": "○○고 방과후 강사 모집", "summary": "접수 취소 방법은 학교로 문의"},
            ]
        )
        result = pipeline.expire_cancelled_programs(db)
        self.assertEqual(result["cancelled"], 1)
        self.assertEqual(db.marked, ["b"])
        self.assertIn("취소", result["hits"][0][1])

    def test_guard_skips_bulk(self):
        rows = [{"id": f"x{i}", "name": f"[취소] {i} 공고", "summary": ""} for i in range(6)]
        rows += [{"id": f"n{i}", "name": f"정상 공고 {i}", "summary": ""} for i in range(4)]
        db = FakeDb(rows)
        result = pipeline.expire_cancelled_programs(db)
        self.assertEqual(result["cancelled"], 0)
        self.assertTrue(result["skipped"])
        self.assertIsNone(db.marked)

    def test_dry_run_writes_nothing(self):
        db = FakeDb([{"id": "b", "name": "○○고 채용 공고 취소 안내", "summary": ""}])
        result = pipeline.expire_cancelled_programs(db, dry_run=True)
        self.assertEqual(result["cancelled"], 1)
        self.assertEqual(result["skipped"], "dry-run")
        self.assertIsNone(db.marked)


if __name__ == "__main__":
    unittest.main()
