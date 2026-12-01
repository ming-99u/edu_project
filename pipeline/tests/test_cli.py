"""CLI 수집 왕복 — 첨부는 '저장할 글'에 받는가(네트워크·키 없이)."""

from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import cli, enrich  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402

NOTICE = """[지침.hwpx]
2026년 맞춤형복지제도 운영계획

4. 적용 대상
❍ 충청북도교육감 소속 공무원

추진절차
① 재직기간 중 건강검진 완료 ② (붙임3) 내 [서식2] 신청서 및
③ 증빙자료 확인 ④ 점수배정 내부결재
"""


def program(source_id: str, posted_at: str) -> NormalizedProgram:
    return NormalizedProgram(
        source="cbe_welfare",
        source_id=source_id,
        name=f"지침 {source_id}",
        url=f"https://cutis.cbe.go.kr/dept-23/na/ntt/selectNttInfo.do?nttSn={source_id}&mi=11230",
        category="맞춤형복지",
        region="충북",
        provider="충청북도교육청",
        summary="맞춤형복지제도 운영계획",
        posted_at=posted_at,
        attachments=[{"name": "지침.hwpx", "url": "https://cutis.cbe.go.kr/upload/a.hwpx"}],
    )


class CollectOrderTest(unittest.TestCase):
    """예전에는 수집 직후 앞쪽 12건에서 첨부를 받은 뒤 정렬·절단해서, 버려질 글에 첨부 비용을 쓰고
    실제로 저장되는 글은 본문 없이 남았다(2026-12-01 실측 6/20건)."""

    class FakeBoard:
        source = type("Source", (), {"label": "충청북도교육청 노사정책과 맞춤형복지"})()

        def __init__(self, *args, **kwargs):
            pass

        def collect(self, **kwargs):
            # 게시판은 최신 글이 뒤에 오기도 한다 — 정렬 전 순서를 일부러 뒤집어 둔다
            return [program("1001", "2026-01-05"), program("1003", "2026-03-02"), program("1002", "2026-02-11")]

    def test_attachments_go_to_rows_that_are_kept(self):
        captured: list[str] = []

        def fake_enrich(programs, **_kwargs):
            captured.extend(item.source_id for item in programs)
            for item in programs:
                item.attachment_text = NOTICE
            return enrich.EnrichStats(tried=len(captured), ok=len(captured))

        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "programs.json"
            with mock.patch("edu_data.cli.adapter", return_value=self.FakeBoard()):
                with mock.patch("edu_data.cli.enrich.enrich", side_effect=fake_enrich):
                    with contextlib.redirect_stdout(io.StringIO()):
                        code = cli.main(
                            [
                                "collect",
                                "--source",
                                "cbe_welfare",
                                "--out",
                                str(out),
                                "--limit",
                                "2",
                                "--attachments",
                                "5",
                            ]
                        )
            self.assertEqual(code, 0)
            self.assertEqual(captured, ["1003", "1002"], "최신 2건(남는 글)에만 첨부를 받는다")
            rows = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual([row["source_id"] for row in rows], ["1003", "1002"])
            self.assertTrue(all(row["attachment_text"] for row in rows), "저장된 글은 본문이 있어야 한다")
            self.assertTrue(all((row.get("guide") or {}).get("practice") for row in rows), "절차까지 이어진다")


if __name__ == "__main__":
    unittest.main()
