"""IndexNow — 보낼 주소 고르기와 본문 모양 (네트워크 없이).

지키려는 것
  1) 공개 글만 보낸다 — 마감으로 내려간 글·초안은 검색에 알리지 않는다
  2) 슬러그의 한글·공백은 주소에서 인코딩된다 (상세 페이지 주소와 같은 모양)
  3) 열쇠 모양이 아니면 보내지 않는다 (열쇠 파일 주소가 깨진 채로 요청하지 않게)
  4) 한 요청은 IndexNow 상한(10,000)을 넘지 않는다
"""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import indexnow  # noqa: E402

SITE = "https://edu.mmooaa.com/"
KEY = "08f4741497752f14f7e6daa1c90f28f5"


def row(slug: str | None, status: str = "published") -> dict:
    return {"slug": slug, "status": status}


class UrlTest(unittest.TestCase):
    def test_published_only_and_unique(self):
        urls = indexnow.program_urls(
            [
                row("cbe-welfare-1569968"),
                row("cbe-welfare-1569968"),  # 같은 글이 대기열·스냅샷 두 번 들어와도 한 번만
                row("pen-hr-1", "expired"),
                row("draft-1", "draft"),
                row(None),
                row("gne-biz-20260220181522457"),
            ],
            SITE,
        )
        self.assertEqual(
            urls,
            [
                "https://edu.mmooaa.com/post/cbe-welfare-1569968",
                "https://edu.mmooaa.com/post/gne-biz-20260220181522457",
            ],
        )

    def test_korean_slug_is_encoded(self):
        self.assertEqual(indexnow.program_urls([row("경기 복지 1")], SITE), [
            "https://edu.mmooaa.com/post/%EA%B2%BD%EA%B8%B0%20%EB%B3%B5%EC%A7%80%201",
        ])

    def test_limit(self):
        rows = [row(f"p-{i}") for i in range(30)]
        self.assertEqual(len(indexnow.program_urls(rows, SITE, limit=10)), 10)


class PayloadTest(unittest.TestCase):
    def test_payload_shape(self):
        payload = indexnow.build_payload(
            ["https://edu.mmooaa.com/post/a"], host="edu.mmooaa.com", key=KEY, key_location=f"{SITE.rstrip('/')}/{KEY}.txt"
        )
        self.assertEqual(payload["host"], "edu.mmooaa.com")
        self.assertEqual(payload["key"], KEY)
        self.assertEqual(payload["urlList"], ["https://edu.mmooaa.com/post/a"])
        self.assertTrue(payload["keyLocation"].endswith(f"/{KEY}.txt"))

    def test_key_shape(self):
        self.assertTrue(indexnow.is_key(KEY))
        self.assertTrue(indexnow.is_key("abcd1234"))
        self.assertFalse(indexnow.is_key(""))
        self.assertFalse(indexnow.is_key("짧음"))
        self.assertFalse(indexnow.is_key("a" * 200))

    def test_bad_key_does_not_send(self):
        result = indexnow.submit(["https://edu.mmooaa.com/post/a"], host="edu.mmooaa.com", key="")
        self.assertFalse(result["ok"])
        self.assertEqual(result["submitted"], 0)
        self.assertIn("열쇠", result["error"])

    def test_empty_list_does_not_send(self):
        result = indexnow.submit([], host="edu.mmooaa.com", key=KEY)
        self.assertFalse(result["ok"])
        self.assertEqual(result["submitted"], 0)


if __name__ == "__main__":
    unittest.main()


class NotifyCliTest(unittest.TestCase):
    """apply-refined 끝의 알림 경로 — 열쇠가 없어도 파이프라인을 멈추지 않는다."""

    def test_dry_run_lists_urls_without_key(self):
        from unittest import mock

        from edu_data import cli  # noqa: E402

        rows = [row("cbe-welfare-1569968"), row("pen-hr-1", "expired")]
        with mock.patch.dict("os.environ", {"INDEXNOW_KEY": ""}, clear=False):
            result = cli.notify_indexnow(rows, site_url="https://edu.mmooaa.com/", dry_run=True)
        self.assertEqual(result["submitted"], 0)
        self.assertEqual(result["error"], "dry-run")

    def test_missing_key_skips_quietly(self):
        from unittest import mock

        from edu_data import cli  # noqa: E402

        with mock.patch.dict("os.environ", {"INDEXNOW_KEY": ""}, clear=False):
            result = cli.notify_indexnow([row("cbe-welfare-1569968")], site_url="https://edu.mmooaa.com")
        self.assertEqual(result["submitted"], 0)
        self.assertEqual(result["error"], "no key")
