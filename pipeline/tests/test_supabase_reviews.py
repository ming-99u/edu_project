"""후기 점검·정리용 Supabase 호출 (네트워크 없이 URL·본문만 확인)."""

from __future__ import annotations

import unittest

from edu_data.supabase import Supabase


class FakeSupabase(Supabase):
    def __init__(self):
        super().__init__("https://example.supabase.co", "service-key")
        self.calls: list[tuple[str, str, object, object]] = []

    def _request(self, method, path, payload=None, *, prefer=None):  # type: ignore[override]
        self.calls.append((method, path, payload, prefer))
        if method == "GET":
            return [{"id": "a", "source_key": "k1", "headline": "h", "topic": "study-leave", "program_id": "p1"}]
        return [{"id": "a"}, {"id": "b"}]


class ReviewDbTest(unittest.TestCase):
    def test_hide_reviews_patches_in_list(self):
        db = FakeSupabase()
        hidden = db.hide_reviews(["11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"])
        method, path, payload, prefer = db.calls[-1]
        self.assertEqual(method, "PATCH")
        self.assertEqual(payload, {"is_hidden": True})
        self.assertEqual(prefer, "return=representation")
        self.assertTrue(path.startswith("edu_program_reviews?id=in.("), path)
        self.assertIn("11111111-1111-1111-1111-111111111111", path)
        self.assertEqual(hidden, 2)

    def test_hide_reviews_without_ids_does_nothing(self):
        db = FakeSupabase()
        self.assertEqual(db.hide_reviews([]), 0)
        self.assertEqual(db.calls, [])

    def test_review_index_reads_keys(self):
        db = FakeSupabase()
        rows = db.review_index()
        self.assertEqual(rows[0]["source_key"], "k1")
        method, path, _, _ = db.calls[-1]
        self.assertEqual(method, "GET")
        self.assertIn("source_key", path)
        self.assertIn("headline", path)


if __name__ == "__main__":
    unittest.main()


class PendingQueueTest(unittest.TestCase):
    """가공 대기열 — 해설 없음·첨부 변경(view) + 가공 규칙 버전이 다른 글 (2026-12-05)."""

    class _Db(Supabase):
        def __init__(self):
            super().__init__("https://example.supabase.co", "service-key")

        def _request(self, method, path, payload=None, *, prefer=None):  # type: ignore[override]
            if path.startswith("edu_refine_queue"):
                return [{"id": "old-hash", "guide": {"version": 2}}]
            # guide->>version=neq.2 — 규칙 버전이 다른 글
            return [
                {"id": "old-hash", "guide": {"version": 2}},
                {"id": "old-version", "guide": {"version": 1}},
                {"id": "no-guide", "guide": None},
            ]

    def test_version_mismatch_rows_are_added_once(self):
        db = self._Db()
        rows = db.pending(limit=10)
        self.assertEqual([row["id"] for row in rows], ["old-hash", "old-version", "no-guide"])

    def test_limit_is_kept(self):
        rows = self._Db().pending(limit=2)
        self.assertEqual(len(rows), 2)
