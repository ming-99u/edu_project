"""2026-12-30 점검 — 교원모아 수정 4건.

* 자료형(지침) 만료 규칙 충돌 — 서울 맞춤형복지 자료 0건
  `cbe_welfare:1569968` · `jje_hr:1465147` · `sen_welfare:20260324135215163` 이 deadline(청구 마감)이
  지났다는 이유로 status='expired' 로 내려가 목록·API·사이트맵·llms 에서 통째로 사라졌다.
  자료형의 deadline 은 신청 마감이 아니라 '청구 마감'이라 지나도 폐기할 자료가 아니다 —
  웹 `/open` 의 "청구 마감이 지난 자료"(lib/open-hub.ts claimDeadlineOf·pastClaim)가 받는 자리다.
  → supabase.expire_programs / _expired_deadline_ids 가 doc_type ∈ material·form 을 빼고,
    도구 SQL(pipeline/tools/fix_1230_edu_material_republish.sql)이 3건을 되돌린다.

* pen_job:1188031 첨부·게시판 접수기간 불일치에 자동 플래그가 없었다
  게시판 2026. 12. 29.~12. 31. 17:00 / 첨부 공고문 "가. 접수 기간: 2026. 12. 21.(월)".
  → refine.schedule_conflict + pipeline 이 extra.schedule_conflict 를 남긴다(값은 그대로).
"""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import pipeline, refine  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402
from edu_data.supabase import Supabase  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
MATERIAL_IDS = ("cbe_welfare:1569968", "jje_hr:1465147", "sen_welfare:20260324135215163")


class _ExpireDb(Supabase):
    """마감 정리 호출만 흉내 낸다 — GET 은 조건별 행, PATCH 는 기록."""

    def __init__(self, rows: list[dict]):
        super().__init__("https://example.supabase.co", "service-key")
        self.rows = rows
        self.calls: list[tuple[str, str, object]] = []

    def _request(self, method, path, payload=None, *, prefer=None):  # type: ignore[override]
        self.calls.append((method, path, payload))
        if method != "GET":
            return None
        # apply_end 가 지난 글 — 이 테스트는 deadline 경로만 본다
        if "apply_end=lt." in path:
            return []
        if "deadline=not.is.null" in path:
            return self.rows
        return []

    def patched_ids(self) -> list[str]:
        out: list[str] = []
        for method, path, _ in self.calls:
            if method != "PATCH" or "id=in.(" not in path:
                continue
            inside = path.split("id=in.(", 1)[1].split(")", 1)[0]
            out.extend(part for part in inside.split(",") if part)
        return out


class MaterialExpireTest(unittest.TestCase):
    """청구 마감이 지난 자료형은 내리지 않는다 — 공고형(notice)은 그대로 내린다."""

    def _rows(self) -> list[dict]:
        return [
            {"id": "cbe_welfare:1569968", "name": "2026년 충북 공무원 맞춤형복지 운영계획",
             "deadline": "2026-12-15", "doc_type": "material"},
            {"id": "jje_hr:1465147", "name": "제주교육청 2026 맞춤형 복지 운영계획",
             "deadline": "2026-12-15", "doc_type": "material"},
            {"id": "sen_welfare:20260324135215163", "name": "서울 공무원·기간제교원 2026 맞춤형복지 업무처리 지침",
             "deadline": "2026-12-02", "doc_type": "form"},
            {"id": "pen_job:1185998", "name": "부산유아교육진흥원 유아놀이상담사 채용",
             "deadline": "2026-12-15", "doc_type": "notice"},
            # 저장된 doc_type 이 없어도 제목이 자료형이면 남긴다 (웹 isMaterialDoc 과 같은 기준)
            {"id": "goegn_help:1358668", "name": "경기도교육청 교육공무직원 복무제도 안내",
             "deadline": "2026-12-20", "doc_type": None},
        ]

    def test_material_and_form_are_kept(self):
        db = _ExpireDb(self._rows())
        gone = db._expired_deadline_ids("2026-12-30")
        self.assertEqual(gone, ["pen_job:1185998"], "공고형만 내린다")

    def test_title_rule_keeps_material_without_doc_type(self):
        self.assertTrue(Supabase.keeps_after_deadline({"name": "2026년 교원 연가·병가 업무처리 지침"}))
        self.assertTrue(Supabase.keeps_after_deadline({"name": "신청서 서식 모음"}))
        self.assertFalse(Supabase.keeps_after_deadline({"name": "기간제교사 채용 공고", "doc_type": "notice"}))
        self.assertTrue(Supabase.keeps_after_deadline({"name": "아무 자료", "doc_type": "material"}))

    def test_select_reads_only_doc_type_not_whole_guide(self):
        db = _ExpireDb(self._rows())
        db._expired_deadline_ids("2026-12-30")
        path = next(path for method, path, _ in db.calls if "deadline=not.is.null" in path)
        self.assertIn("doc_type", path)
        self.assertNotIn("select=guide", path, "guide 통째로 읽지 않는다")

    def test_expire_programs_patches_only_notice(self):
        db = _ExpireDb(self._rows())
        count = db.expire_programs("2026-12-30")
        self.assertEqual(count, 1)
        self.assertEqual(db.patched_ids(), ["pen_job%3A1185998"])

    def test_future_deadline_is_not_expired(self):
        db = _ExpireDb([{"id": "pen_job:1", "name": "채용 공고", "deadline": "2027-01-05", "doc_type": "notice"}])
        self.assertEqual(db._expired_deadline_ids("2026-12-30"), [])


class ScheduleConflictTest(unittest.TestCase):
    """pen_job:1188031 — 첨부 공고문 접수기간(12. 21.)이 게시판(12. 29.~12. 31.)과 다르다."""

    BOARD_START = "2026-12-29"
    BOARD_END = "2026-12-31"
    # 첨부 공고문(HWPX) 발췌 — 2026-12-30 점검에서 화면 근거 보기에 적힌 문장 그대로
    ATTACHMENT = (
        "2027학년도 학력인정 부산예원고등학교 기간제교사 채용공고문\n"
        "1. 채용 과목 및 인원: 국어 1명, 영어 3명, 수학 1명, 과학 2명, 체육 1명, 일본어 2명, 정보 2명, 미용 3명\n"
        "2. 채용 기간: 2027. 03. 01. ~ 2027. 12. 31.(추후 재계약 가능)\n"
        "가. 접수 기간: 2026. 12. 21.(월)\n"
        "나. 접수 방법: 담당자 이메일(rkwodhksdl@naver.com)로 접수\n"
        "다. 기타 자세한 사항은 공고문을 참조하여 주시기 바랍니다.\n"
    )

    def test_labeled_single_date_is_read(self):
        self.assertEqual(refine._labeled_period_date(self.ATTACHMENT), "2026-12-21")

    def test_conflict_is_flagged_without_changing_dates(self):
        conflict = refine.schedule_conflict(self.BOARD_START, self.BOARD_END, self.ATTACHMENT, posted_at="2026-12-29")
        self.assertIsNotNone(conflict)
        self.assertEqual(conflict["board"], {"start": "2026-12-29", "end": "2026-12-31"})
        self.assertEqual(conflict["attachment"], {"start": "2026-12-21", "end": None})
        self.assertEqual(conflict["fields"], ["start"])
        self.assertEqual(conflict["chosen"], "board", "게시판 값을 그대로 둔다")

    def test_same_period_is_not_a_conflict(self):
        text = "3. 접수 기간: 2026. 12. 29.(화) ~ 12.31.(목) 17:00 까지"
        self.assertIsNone(refine.schedule_conflict(self.BOARD_START, self.BOARD_END, text, posted_at="2026-12-29"))

    def test_no_period_in_attachment_is_not_a_conflict(self):
        self.assertIsNone(
            refine.schedule_conflict(self.BOARD_START, self.BOARD_END, "채용 공고문입니다. 서식 1~4를 작성하세요.", posted_at="2026-12-29")
        )

    def test_no_board_period_is_not_a_conflict(self):
        # 게시판 기간을 첨부에서 채우는 글 — 충돌이 아니라 보강이다
        self.assertIsNone(refine.schedule_conflict(None, None, self.ATTACHMENT, posted_at="2026-12-29"))

    def test_pipeline_puts_flag_in_extra(self):
        program = NormalizedProgram(
            source="pen_job",
            source_id="1188031",
            name="2027학년도 학력인정 부산예원고등학교 기간제 교사 채용",
            url="https://www.pen.go.kr/main/na/ntt/selectNttInfo.do?nttSn=1188031",
            category="기간제·공무직",
            region="부산",
            provider="부산광역시교육청",
            summary="원서는 2026. 12. 29.~12. 31. 17:00까지 이메일로 접수한다.",
            apply_start=self.BOARD_START,
            apply_end=self.BOARD_END,
            posted_at="2026-12-29",
            attachment_text=self.ATTACHMENT,
        )
        row = pipeline.program_to_row(program)
        conflict = (row.get("extra") or {}).get("schedule_conflict")
        self.assertEqual(conflict["attachment"]["start"], "2026-12-21")
        # 플래그만 남기고 화면 값은 게시판 그대로
        self.assertEqual(row["apply_start"], self.BOARD_START)
        self.assertEqual(row["apply_end"], self.BOARD_END)


class RepublishSqlTest(unittest.TestCase):
    """동반 SQL — 3건만, 현재 expired + 자료형일 때만 되돌린다(파괴적 구문 없음)."""

    @classmethod
    def setUpClass(cls):
        cls.sql = (ROOT / "tools" / "fix_1230_edu_material_republish.sql").read_text(encoding="utf-8")

    def test_covers_three_material_rows(self):
        for program_id in MATERIAL_IDS:
            self.assertIn(f"'{program_id}'", self.sql)

    def test_guards_on_expired_and_doc_type(self):
        self.assertIn("set status = 'published'", self.sql)
        self.assertIn("and status = 'expired'", self.sql)
        self.assertIn("in ('material', 'form')", self.sql)

    def test_not_destructive(self):
        # 주석(--)을 뺀 실제 문장만 본다
        statements = "\n".join(line for line in self.sql.splitlines() if not line.lstrip().startswith("--"))
        upper = statements.upper()
        for word in ("DELETE ", "DROP ", "TRUNCATE"):
            self.assertNotIn(word, upper)
        self.assertNotIn("CONTENT_HASH", upper, "원문 지문은 건드리지 않는다")
        self.assertNotIn("DELETED_AT =", upper)


if __name__ == "__main__":
    unittest.main()
