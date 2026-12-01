"""실무 체크포인트 — 절차 표시 주변만 잘라 담고(practice_slice), 원문에 있는 것만 뽑는지(practice).

지키려는 것
 1) 8,000자 상한 **밖**의 결재선·청구 절차를 살린다 — 충북 운영계획(18,065자)의 절차 표가 8,000자 뒤에 있다
 2) ①~⑳·⇨ 로 적힌 표를 라벨 없이도 단계로 읽는다(교육청 지침은 "추진절차" 라벨을 안 쓰기도 한다)
 3) 원문에 없는 결재선·서류·메뉴 경로를 만들지 않는다 — 모르면 unknown·빈 칸
 4) 스캔 PDF 처럼 글자가 거의 없으면 confidence none(화면은 블록을 숨긴다)
"""

from __future__ import annotations

import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import enrich, refine

TABLE = """[2026년 공무원 맞춤형복지제도 운영계획.hwpx]
가. 기본복지점수: 1,000점 일률 배정
나. 가족복지점수: 배우자 100점, 자녀 첫째 50점
① 재직기간 중 건강검진 완료 ② (붙임3) 내 [서식2] 신청서 및 | ⇨ | ③ 증빙자료 확인
④ 점수배정 내부결재 ⑤ 시스템 점수 배정 | ⇨ | ⑥ 복지점수 청구
* 영수증 청구의 경우 기관운영자의 "승인" 절차 필요
"""


class PracticeSliceTest(unittest.TestCase):
    def test_keeps_windows_past_the_8000_char_limit(self):
        filler = "가" * 12_000  # 8,000자 상한 훨씬 뒤
        text = f"{'본문 ' * 500}\n{filler}\n{TABLE}"
        sliced = enrich.practice_slice(text, max_chars=3_000)
        self.assertIn("점수배정 내부결재", sliced, "8,000자 뒤의 절차 표가 잘리면 안 된다")
        self.assertIn("복지점수 청구", sliced)
        self.assertLessEqual(len(sliced), 3_000)

    def test_no_flow_markers_means_empty(self):
        self.assertEqual(enrich.practice_slice("평범한 공고문입니다. 신청 기간은 3월입니다."), "")
        self.assertEqual(enrich.practice_slice(""), "")

    def test_merges_overlapping_windows(self):
        sliced = enrich.practice_slice(TABLE, window=600, max_chars=3_000)
        self.assertEqual(sliced.count("…"), sliced.count("\n…\n"), "구간 사이에만 생략 표시")
        self.assertTrue(sliced.startswith("[2026년 공무원") or "건강검진" in sliced)

    def test_flow_markers_win_over_table_headers(self):
        """목차·표 머리의 `구 분`·`복지점수 청구` 가 예산을 먼저 먹지 않게 — ①~⑳ 이 있으면 그것만 쓴다.

        2026-12-01 실제 충북 「2026년 공무원 맞춤형복지제도 운영계획」(18,065자)에서
        결재선(7,152자 지점)이 통째로 빠져 practice 가 confidence none 이 됐다.
        """
        front = (
            "목 차\nⅡ. 맞춤형복지 항목 설계 3 Ⅲ. 복지점수 배정 Ⅳ. 복지점수 관리\n"
            "Ⅴ. 복지점수 청구, 지급, 정산 Ⅵ. 행정사항\n"
            "구 분 | 기 간 | 적용 배제 또는 제한 기준\n"
            "복지점수 청구 | 2026. 12. 15.\n"
        ) * 6  # 앞쪽에 라벨·표 머리가 반복되는 실제 지침 모양
        body = front + "가. 기본복지점수: 1,000점\n" + TABLE
        sliced = enrich.practice_slice(body, max_chars=3_000)
        self.assertIn("점수배정 내부결재", sliced)
        self.assertLessEqual(len(sliced), 3_000)
        practice = refine.build_practice(
            {"practice_text": sliced, "attachments": [{"name": "지침.hwpx", "url": "https://a"}]},
            seed={"items": []},
        )
        self.assertEqual(practice["confidence"], "high", "절차가 살아 있으면 none 이 아니어야 한다")
        self.assertEqual(len(practice["steps"]), 6)


class BuildPracticeTest(unittest.TestCase):
    def test_table_without_label(self):
        program = {
            "name": "2026년 공무원 맞춤형복지제도 운영계획",
            "attachments": [{"name": "2026년 공무원 맞춤형복지제도 운영계획.hwpx", "url": "https://cutis.cbe.go.kr/upload/a.hwpx"}],
            "practice_text": TABLE,
        }
        practice = refine.build_practice(program, seed={"items": []})
        self.assertEqual(practice["confidence"], "high")
        self.assertEqual(practice["approvalPath"], "school", "내부결재가 있으니 학교 결재선")
        self.assertEqual(len(practice["steps"]), 6)
        self.assertEqual(practice["steps"][0]["action"], "재직기간 중 건강검진 완료")
        self.assertEqual(practice["steps"][-1]["action"], "복지점수 청구")
        self.assertTrue(practice["basis"][0]["quote"].startswith("재직기간 중"))
        self.assertEqual(practice["basis"][0]["from"], "2026년 공무원 맞춤형복지제도 운영계획.hwpx")
        self.assertEqual([d["name"] for d in practice["docs"]], ["신청서"])
        self.assertEqual(practice["docs"][0]["form"], "붙임3")

    def test_label_style_steps(self):
        text = """추진절차
1) 신청서 작성
2) 담당(행정실) 확인
3) 학교장 결재 후 교육지원청으로 공문 제출
"""
        practice = refine.build_practice({"practice_text": text}, seed={"items": []})
        self.assertGreaterEqual(len(practice["steps"]), 2)
        self.assertEqual(practice["approvalPath"], "mixed", "학교장 결재 + 교육지원청 제출")
        self.assertEqual(practice["steps"][1]["actor"], "행정실")

    def test_neis_path_only_when_written(self):
        with_path = refine.build_practice(
            {"practice_text": "휴가 신청은 NEIS > 복무 > 휴가신청 에서 상신합니다."}, seed={"items": []}
        )
        self.assertEqual(with_path["neis"], [{"system": "NEIS", "path": "복무 > 휴가신청", "note": ""}])

        no_path = refine.build_practice(
            {"practice_text": "① 신청서 작성 NEIS에서 상신 ② 학교장 승인"}, seed={"items": []}
        )
        self.assertEqual(no_path["neis"], [], "메뉴 경로가 원문에 없으면 지어내지 않는다")
        self.assertEqual(refine.build_practice({"practice_text": "NEIS에서 휴가를 신청합니다."}, seed={"items": []})["confidence"], "none")

    def test_scanned_pdf_is_none(self):
        practice = refine.build_practice({"practice_text": "청구 안내 2026", "attachment_text": ""}, seed={"items": []})
        self.assertEqual(practice["confidence"], "none", "글자가 거의 없으면 화면이 블록을 숨긴다")

    def test_no_text_means_no_practice(self):
        self.assertIsNone(refine.build_practice({"name": "안내"}, seed={"items": []}))

    def test_seed_overrides_rules(self):
        seed = {
            "items": [
                {
                    "match": {"id": "cbe_welfare:1569968"},
                    "practice": {
                        "confidence": "high",
                        "approvalPath": "school",
                        "approvalNote": "④ 점수배정 내부결재 → ⑤ 시스템 점수 배정",
                        "steps": [{"n": 1, "action": "건강검진 완료"}],
                        "basis": [{"quote": "① 재직기간 중 건강검진 완료", "from": "운영계획.hwpx"}],
                    },
                }
            ]
        }
        program = {"source": "cbe_welfare", "source_id": "1569968", "practice_text": TABLE}
        practice = refine.build_practice(program, seed=seed)
        self.assertEqual(practice["steps"], [{"n": 1, "actor": "", "action": "건강검진 완료", "system": "", "note": ""}])
        self.assertEqual(practice["approvalPath"], "school")

    def test_real_seed_file_loads(self):
        seed = refine.load_practice_seed()
        self.assertGreaterEqual(len(seed["items"]), 1, "확인된 시드가 최소 1건은 있어야 한다")
        program = {"source": "cbe_welfare", "source_id": "1569968", "practice_text": TABLE}
        practice = refine.build_practice(program, seed=seed)
        self.assertEqual(practice["confidence"], "high")
        self.assertEqual(len(practice["steps"]), 6)
        quote = practice["basis"][0]["quote"]
        self.assertLessEqual(len(quote), 200, "근거 인용은 200자 이내")
        self.assertIn("점수배정 내부결재", quote)

    def test_guide_carries_practice(self):
        guide = refine.build_guide(
            {
                "name": "2026년 공무원 맞춤형복지제도 운영계획",
                "provider": "충청북도교육청",
                "attachments": [{"name": "운영계획.hwpx", "url": "https://cutis.cbe.go.kr/upload/a.hwpx"}],
                "practice_text": TABLE,
                "attachment_text": TABLE,
            }
        )
        self.assertIn("practice", guide)
        self.assertEqual(guide["practice"]["version"], refine.PRACTICE_VERSION)
        json.dumps(guide, ensure_ascii=False)  # jsonb 로 저장 가능한 모양


if __name__ == "__main__":
    unittest.main()
