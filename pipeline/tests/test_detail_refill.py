"""본문이 빈 글의 상세 재조회 (2026-12-15).

pen_job:1186295 — 수집 회차에 상세 조회가 실패해 `extra.body_text` 0자·status='pending' 으로 저장됐고,
글이 게시판 1쪽에서 밀려나 다시 읽히지 않아 영영 대기·404 였다. 저장된 글 주소로 상세만 다시 읽는다.
"""

import unittest

from edu_data import pipeline


class FakeDb:
    def __init__(self, rows):
        self.rows = [dict(row) for row in rows]
        self.patched = []

    def rows_without_source_text(self, *, limit=20):
        return self.rows[:limit]

    def patch_program(self, program_id, fields, *, content_hash):
        self.patched.append({"id": program_id, "fields": fields, "content_hash": content_hash})
        return True


def _row(program_id="pen_job:1186295", *, tries=0):
    return {
        "id": program_id,
        "source": "pen_job",
        "source_id": "1186295",
        "name": "2027년 부산혜남학교 기사 채용",
        "url": "https://www.pen.go.kr/main/na/ntt/selectNttInfo.do?nttSn=1186295",
        "status": "pending",
        "content_hash": "h1",
        "extra": {"detail_refill_tries": tries} if tries else {},
    }


class DetailRefillTest(unittest.TestCase):
    def test_fills_body_and_dates(self):
        db = FakeDb([_row()])
        seen = []

        def fetch(source, source_id, name):
            seen.append((source, source_id, name))
            return {
                "body_text": "1. 접수기간: 2026. 12. 14. ~ 12. 18. 10:00\n2. 근무: 주 20시간",
                "content_html": "<p>본문</p>",
                "apply_start": "2026-12-14",
                "apply_end": "2026-12-18",
                "extra": {"body_text": "1. 접수기간: 2026. 12. 14. ~ 12. 18. 10:00"},
            }

        report = pipeline.detail_refill(db, limit=3, fetch=fetch)
        self.assertEqual(seen, [("pen_job", "1186295", "2027년 부산혜남학교 기사 채용")])
        self.assertEqual(report["filled"], ["pen_job:1186295"])
        fields = db.patched[0]["fields"]
        self.assertIn("접수기간", fields["body_text"])
        self.assertEqual(fields["apply_end"], "2026-12-18")
        self.assertEqual(fields["extra"]["body_text"], "1. 접수기간: 2026. 12. 14. ~ 12. 18. 10:00")
        self.assertEqual(fields["extra"]["detail_refill_tries"], 1, "시도 횟수를 남긴다")

    def test_empty_fetch_counts_a_try(self):
        db = FakeDb([_row()])
        report = pipeline.detail_refill(db, limit=3, fetch=lambda *args: None)
        self.assertEqual(report["failed"], ["pen_job:1186295"])
        self.assertEqual(db.patched[0]["fields"]["extra"]["detail_refill_tries"], 1)
        self.assertNotIn("body_text", db.patched[0]["fields"])

    def test_gives_up_after_three_tries(self):
        db = FakeDb([_row(tries=pipeline.DETAIL_REFILL_TRIES)])
        called = []
        report = pipeline.detail_refill(db, limit=3, fetch=lambda *args: called.append(1) or None)
        self.assertEqual(called, [], "세 번 실패한 글은 다시 읽지 않는다")
        self.assertEqual(report["skipped"], ["pen_job:1186295"])
        self.assertEqual(db.patched, [])

    def test_without_fetcher_does_nothing(self):
        db = FakeDb([_row()])
        report = pipeline.detail_refill(db, limit=3)
        self.assertEqual(report["filled"], [])
        self.assertEqual(db.patched, [])

    def test_db_error_is_reported_not_raised(self):
        class Broken(FakeDb):
            def rows_without_source_text(self, *, limit=20):
                raise RuntimeError("column body_text does not exist")

        report = pipeline.detail_refill(Broken([]), limit=3, fetch=lambda *args: None)
        self.assertEqual(len(report["errors"]), 1)
        self.assertIn("body_text", report["errors"][0]["error"])


if __name__ == "__main__":
    unittest.main()
