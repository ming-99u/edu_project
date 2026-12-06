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

from edu_data import enrich, pipeline, refine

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


    def test_statute_clause_numbering_is_not_a_step(self):
        """①~⑳ 은 조문 번호로도 쓰인다 — 법령 인용이 '이 순서로 하세요' 로 올라가면 안 된다.

        2026-12-02 실제 수집분(부산 장기재직휴가 지침·충북 단체협약 해설)에서 ①②③ 이
        「지방공무원 복무규정」·협약 조문이라 화면에 "1. 공무원의 재직기간은 …" 이 절차로 보였다.
        """
        statute = (
            "「지방공무원 복무규정」제7조제2항 ② 제1항에서 \"재직기간\"이란 연월일수로 계산한 재직기간을 말한다. "
            "① 공무원의 재직기간은 공무원으로 임명된 날이 속하는 달부터 계산한다. "
            "① 조합원이 공직선거 출마를 위한 휴직을 신청한 경우 예비후보자 등록을 위해 휴직할 수 있다."
        )
        practice = refine.build_practice({"practice_text": statute}, seed={"items": []})
        self.assertEqual(practice["confidence"], "none", "조문은 절차가 아니다 — 블록을 숨긴다")
        self.assertEqual(practice.get("steps") or [], [])

    def test_flow_rows_becomes_steps(self):
        """`⇩ 결재 [ ☞ …` 흐름은 조문이 섞인 지침에서도 절차다 — ⇩ 뒤의 단계 이름을 쓴다."""
        flow = (
            "「지방공무원 복무규정」제7조제2항 ② 재직기간은 연월일수로 계산한다. "
            "근무상황 종류: 특별휴가/장기재직휴가 ⇩ 결재 [ | ☞ | 재직기간 등 나이스 확인 후 결재 "
            "⇩ 휴가실시 [ | ☞ | 긴급 연락이 가능하도록 비상연락체계 유지 "
            "⇩ 장기재직휴가 부당 사용 여부 관리 [ | ☞ | 부당 사용 여부 확인"
        )
        practice = refine.build_practice({"practice_text": flow}, seed={"items": []})
        self.assertEqual([step["action"] for step in practice["steps"]], ["결재", "휴가실시", "장기재직휴가 부당 사용 여부 관리"])
        self.assertEqual(practice["steps"][0]["note"][:6], "재직기간 등")
        self.assertEqual(practice["confidence"], "high")

    def test_target_list_is_not_steps(self):
        """지원대상 목록은 단계가 아니다 — 목록이 절차로 둔갑하면 첫 화면이 틀린 안내가 된다."""
        text = (
            "① 중앙행정기관 및 소속기관 ② 지방자치단체 ③ 교육청 및 국·공립 교육기관 "
            "④ 공공기관 ⑤ 자회사 ⑥ 지방공기업"
        )
        practice = refine.build_practice({"practice_text": text}, seed={"items": []})
        self.assertEqual(practice.get("steps") or [], [])
        self.assertEqual(practice["confidence"], "none")

    def test_schedule_table_is_not_steps(self):
        """날짜·부서만 있는 시행 일정표는 절차가 아니다.

        2026-12-03 경남 「2027년 교육공무직원 전보시행 계획」에서 일정표가 단계로 올라가
        화면에 "1. 채용전 … 8월~9월 노사협력과 / 4. 9.18. 학교" 가 *이 순서로 하세요* 로 보였다.
        """
        schedule = (
            "근거: 「경상남도교육청 교육공무직원 전보 등 관리 규정」 "
            "추진 일정 ⇩ 채용전, 관외 전보 우선 기회 제공 8월~ 9월 노사협력과 "
            "⇩ 9월 직종 본청 사업부서 → 노사협력과 채용 수요 지역인원 제출 "
            "⇩ 9.17. 노사협력과 2027년 교육공무직원 전보 시행계획 확정 및 알림 "
            "⇩ 9.18. 학교 ⇩ 10.20. 노사협력과 관외 전보 확정 알림 "
            "⇩ 12.14.~12.21. 학교 ⇩ 2027.1월 교육지원청 관내 인사 교류 결과 발표"
        )
        practice = refine.build_practice({"practice_text": schedule}, seed={"items": []})
        self.assertEqual(practice.get("steps") or [], [], "일정표는 단계가 아니다")
        self.assertEqual(practice["confidence"], "none")
        # 규칙이 "절차 없음"을 확인한 경우라 다음 단계가 옛 절차를 되살리면 안 된다
        self.assertEqual(practice.get("reason"), "schedule")

    def test_table_of_contents_tail_is_not_a_target(self):
        """목차 줄("2. 적용 대상자 1")에서 라벨 일부가 걸리면 "자 1" 이 '누가' 칸에 남는다."""
        text = (
            "목 차\n1. 적용 기간 1\n2. 적용 대상자 1\n3. 적용 배제자 및 별도 기준 적용자 2\n"
            "2. 적용 대상자\n□ 다음의 조건에 모두 해당하는 경우에 한하여 맞춤형복지 적용\n"
            "① 교육공무직원(공무원이 아닌 근로자) ※대체직 포함\n② 2026. 1. 1. 기준일 현재 계속근로기간 1년 이상"
        )
        targets = refine._after(text, ("적용 대상", "지원 대상", "신청 대상", "대상자", "대상"), max_items=4)
        self.assertEqual(targets[0], "교육공무직원(공무원이 아닌 근로자) ※대체직 포함")
        for value in targets:
            self.assertNotIn("자 1", value)

    def test_target_label_without_space(self):
        """붙여 쓴 라벨("□ 적용대상")도 '누가' 칸으로 읽는다 — 부산 학습휴가 지침(2026-12-04)."""
        text = (
            "Ⅲ | | 학습휴가 운영\n□ 적용대상\n◦ 부산광역시교육감 소속 지방공무원\n□ 기본방침\n◦ 업무에 지장이 없는 범위"
        )
        targets = refine._after(text, refine.TARGET_LABELS, max_items=1)
        self.assertEqual(targets[0], "부산광역시교육감 소속 지방공무원")

        lesson = (
            "2026년 맞춤형복지제도 운영계획\n신청기한: 2026. 12. 15.\n지원대상\n▶ 공무원 및 사립학교 교직원"
        )
        self.assertIn("공무원", refine._after(lesson, refine.TARGET_LABELS, max_items=1)[0])

    def test_target_in_article_sentence(self):
        """내규는 라벨이 아니라 조문으로 적는다 — "적용대상 기관은 제주특별자치도교육청"(2026-12-06).

        제주 당직근무 시행내규는 이 한 줄이 전부인데 '누가' 칸이 비어 자료형 공개 기준을 못 넘겼다.
        """
        text = (
            "제주특별자치도교육청 당직근무 시행내규\n"
            "제1조(목적) 이 지침은 필요한 사항을 규정함을 목적으로 한다.\n"
            "제2조(적용범위) 이 지침의 적용대상 기관은 제주특별자치도교육청(이하 “도교육청”이라 한다)으로 한다.\n"
            "제3조(당직근무 방법) 전자기계경비의 외부용역에 의한 경비와 당직근무를 병행하여 운영한다."
        )
        self.assertEqual(refine._target_sentences(text), ["제주특별자치도교육청"])

        guide = refine.build_guide({"name": "당직근무 시행내규", "attachment_text": text})
        self.assertEqual(guide["quick"]["who"], "제주특별자치도교육청")
        self.assertEqual(guide["doc_type"], refine.DOC_MATERIAL)

    def test_label_glued_to_another_word_is_not_a_target(self):
        """"대상포진진단비"는 라벨 "대상"이 아니다 — 제주 단체보험 청구서류 표(2026-12-06).

        화면 '적용 대상' 칸에 "포진진단비"가 떠 있었다. 라벨 뒤에 곷바로 다른 글자가 붙으면 다른 낱말이다.
        """
        text = (
            "보험금청구 구비서류\n입원일당\n1. 병명 확인되는 입퇴원확인서\n"
            "대상포진진단비\n(FAX 접수) 1. 진단서(확정)\n암진단비\n(원본 접수) 1. 암확정진단서"
        )
        self.assertEqual(refine._after(text, refine.TARGET_LABELS, max_items=1), [])

        # 조사가 붙은 라벨은 지금처럼 읽는다
        self.assertEqual(refine._after("적용대상은 교육공무직원", refine.TARGET_LABELS, max_items=1)[0], "교육공무직원")

    def test_target_sentence_pointing_to_list_is_not_a_value(self):
        """"적용대상은 다음과 같다"는 값이 아니다 — 목록은 라벨(`_after`)이 읽는다."""
        text = "적용대상은 다음과 같다.\n❍ 교육공무직원\n❍ 기간제 교원"
        self.assertEqual(refine._target_sentences(text), [])
        self.assertEqual(refine._after(text, refine.TARGET_LABELS, max_items=2)[0], "교육공무직원")

    def test_schedule_reason_survives_merge(self):
        """일정표로 판정한 절차는 옛 해설을 되살리지 않는다(퇴행 방지 규칙의 예외)."""
        old = {"practice": {"steps": [{"n": 1, "action": "9.18. 학교"}], "confidence": "high"}}
        new = {"practice": {"steps": [], "confidence": "none", "reason": "schedule"}}
        merged = pipeline.merge_guide(old, new)
        self.assertEqual(merged["practice"].get("steps"), [])
        # 이유 없이 절차가 빈 경우(첨부를 2,500자만 저장해 다시 뽑았을 때)는 옛 절차를 남긴다
        keep = pipeline.merge_guide(old, {"practice": {"steps": [], "confidence": "none"}})
        self.assertEqual(len(keep["practice"]["steps"]), 1)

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


class GuideStyleStepsTest(unittest.TestCase):
    """지침형 자료의 절차 표기 — Ⅲ·Ⅳ 목차 아래 불릿, 표 행 (2026-12-05).

    지침·운영계획은 "추진절차" 라벨도 ①~⑳ 도 안 쓰고 `Ⅲ. 신청 및 승인` 아래 ‣ 불릿이나
    `신청 | 담당 | 내용` 표로 적는다. 라벨·번호만 보면 이런 글이 "절차 없음"이 된다.
    """

    SECTION = """부산광역시교육감 소속 지방공무원 유연근무제 운영지침
Ⅰ. 목적
이 지침은 유연근무제 운영에 관한 사항을 정한다.
Ⅱ. 적용대상
◦ 부산광역시교육감 소속 지방공무원
Ⅲ. 신청 및 승인
‣ 신청자는 유연근무 신청서를 작성하여 학교장에게 제출한다.
‣ 학교장은 신청 내용을 검토한 뒤 승인 여부를 결정한다.
‣ 승인된 사항은 NEIS에 등록한다.
Ⅳ. 운영
◦ 근무시간은 주 40시간을 기준으로 한다.
"""

    TABLE = """2026년 유연근무제 운영
| 구분 | 담당 | 내용 |
| 신청 | 교직원 | 유연근무 신청서를 작성해 학교장에게 제출 |
| 검토 | 학교장 | 근무 계획 검토 후 승인 여부 결정 |
| 등록 | 행정실 | NEIS에 근무 유형 등록 |
| 제출서류 | - | 유연근무 신청서, 근무계획서 |
"""

    def test_section_bullets_become_steps(self):
        steps = refine._section_steps(self.SECTION)
        self.assertEqual(len(steps), 3, steps)
        self.assertIn("검토", steps[1])
        practice = refine.build_practice(
            {"practice_text": self.SECTION, "attachments": [{"name": "지침.hwpx", "url": "https://a"}]},
            seed={"items": []},
        )
        self.assertEqual(practice["confidence"], "high")
        self.assertEqual(len(practice["steps"]), 3)
        # "신청자는 … 학교장에게 제출한다" 의 주어는 신청자다 — 마지막에 나온 학교장이 아니다
        self.assertEqual(practice["steps"][0]["actor"], "신청자")
        self.assertEqual(practice["steps"][1]["actor"], "학교장")
        self.assertTrue(practice["basis"][0]["quote"].startswith("신청자는"))

    def test_table_rows_become_steps_with_actor(self):
        practice = refine.build_practice(
            {"practice_text": self.TABLE, "attachments": [{"name": "지침.hwpx", "url": "https://a"}]},
            seed={"items": []},
        )
        self.assertEqual(practice["confidence"], "high")
        self.assertEqual(
            [step["action"] for step in practice["steps"]],
            ["유연근무 신청서를 작성해 학교장에게 제출", "근무 계획 검토 후 승인 여부 결정", "NEIS에 근무 유형 등록"],
        )
        self.assertEqual([step["actor"] for step in practice["steps"]], ["신청자", "학교장", "행정실"])
        self.assertEqual(practice["steps"][2]["system"], "NEIS")

    def test_table_docs_are_collected(self):
        """`| 제출서류 | - | 신청서, 근무계획서 |` 는 단계가 아니라 챙길 서류다."""
        docs = refine._docs_from_table(self.TABLE)
        self.assertEqual([doc["name"] for doc in docs], ["유연근무 신청서", "근무계획서"])
        self.assertEqual([step for step in refine._table_steps(self.TABLE) if "제출서류" in step[0]], [])

    def test_plain_body_is_still_not_steps(self):
        """목차 제목만 있고 그 아래가 설명 문장이면 단계로 올리지 않는다."""
        text = "Ⅲ. 신청 및 승인\n◦ 이 지침은 2025년 1월 1일부터 시행한다."
        self.assertEqual(refine._section_steps(text), [])

    def test_practice_slice_catches_section_headings(self):
        """라벨·①~⑳·⇨ 이 없어도 Ⅲ·Ⅳ 목차 주변을 잘라 와야 build_practice 가 절차를 본다."""
        filler = "◦ 근무시간은 주 40시간을 기준으로 한다. " * 300
        text = f"{filler}\nⅢ. 신청 및 승인\n{self.SECTION.split('Ⅲ. 신청 및 승인')[1]}"
        sliced = enrich.practice_slice(text, max_chars=3_000)
        self.assertIn("Ⅲ. 신청 및 승인", sliced)
        self.assertIn("NEIS에 등록", sliced)


class LongGuideProcedureTest(unittest.TestCase):
    """긴 지침서의 절차 본문 살리기 — 2026-12-06 공개 14건 빈 체크포인트 점검.

    증상: 경기 기간제 맞춤형복지 기준(39,056자)·제주 유연근무제(20,312자)·경기 급여 매뉴얼은
    앞쪽 목차·총칙의 ①이 practice_text 예산(3,000자)을 다 먹어, 뒤쪽 `청구 절차`·`신청 및 승인`이
    통째로 빠졌다. 화면에는 "실무 체크포인트"가 없거나, 변경사항 목록이 절차처럼 올라왔다.
    """

    CHARGE = (
        "2) 등록한 카드 사용·청구 절차\n"
        "○ 수동청구 : 등록한 카드로 결제 시 사용자의 신청이 있어야 카드청구 및 승인 됨\n"
        "- 카드사용 ⇨ 시스템에서 매출내역 선택(신청) ⇨ 지급처리\n"
        "○ 영수증청구 : 선사용 ⇨ 영수증 및 증빙자료를 스캔·첨부하여 신청 ⇨ 승인 처리(행정실) ⇨ 지급처리\n"
        "4) 지급일 및 지급계좌\n"
        "○ 승인된 날 기준으로 다음달 17일 개인별 계좌로 이체\n"
    )

    def test_charge_section_survives_the_budget(self):
        front = ("Ⅰ. 총칙 1\n① 적용 대상은 다음과 같다. ② 지급 대상 ③ 행정 사항\n" * 40)
        filler = "◦ 복지점수는 당해 연도 내에 사용하는 것을 원칙으로 한다. " * 600
        text = f"{front}{filler}\n{self.CHARGE}"
        sliced = enrich.practice_slice(text)
        self.assertIn("등록한 카드 사용·청구 절차", sliced, "예산이 늘어 절차 본문이 살아야 한다")
        practice = refine.build_practice({"practice_text": sliced}, seed={"items": []})
        self.assertIn("청구", " ".join(step["action"] for step in practice["steps"]))
        self.assertEqual(practice["confidence"], "high")

    def test_section_bullets_with_colons_become_steps(self):
        text = (
            "Ⅱ. 신청 및 승인\n"
            "❍ 신청시기: 당일까지 신청하되 당일 24시까지 기관(부서)장 승인\n"
            "❍ 신청방법: 시차출퇴근형 신청서(첨부 서식) 내부결재\n"
            "❍ 승인: 기관(부서)장은 업무수행에 특별한 지장이 없는 한 승인\n"
        )
        practice = refine.build_practice({"practice_text": text}, seed={"items": []})
        actions = [step["action"] for step in practice["steps"]]
        self.assertGreaterEqual(len(actions), 3)
        self.assertTrue(actions[0].startswith("신청시기"))
        self.assertIn("신청방법", " ".join(actions))

    def test_change_notice_table_is_not_steps(self):
        """변경사항 표(`구 분 | 년도2025 | 년도2026 | 기준금액 | 변경내용 | 적용시기`)는 절차가 아니다."""
        text = (
            "주요 변경 사항\n"
            "구 분 | 년도2025 | 년도2026 | 기준금액 | 변경내용 | 적용시기\n"
            "기본급 | 2,266,000 | 2,344,500 | 78,500 인상 | 신청 서류 추가 | 2026.1\n"
            "① — ‣ 소정근로일 관련 근거 규정 명시 - 취업규칙 개정 사항 추가\n"
            "② — ‣ 휴일 근무 시 복무처리 방법 설명 추가 - 상신 방법 변경\n"
        )
        practice = refine.build_practice({"practice_text": text}, seed={"items": []})
        self.assertEqual(practice.get("steps") or [], [], "변경사항 목록이 '이 순서로 하세요' 가 되면 안 된다")

    def test_table_of_contents_line_is_not_a_heading(self):
        """`Ⅸ. 맞춤형복지제도 업무 처리 서식 35` 는 목차 줄이다 — 그 아래 변경사항을 절차로 올리지 않는다."""
        text = (
            "Ⅸ. 맞춤형복지제도 업무 처리 서식 35\n"
            "⋅사후배정(청구 지급, 증빙 필요)   ○ (변경)\n"
            "⋅의료비 보장   ○ (변경)\n"
            "선배정(자동 차감, 증빙 불필요)\n"
        )
        practice = refine.build_practice({"practice_text": text}, seed={"items": []})
        self.assertEqual(practice.get("steps") or [], [])

    def test_two_cell_flow_fragment_is_not_steps(self):
        """⇨ 두 칸만 우연히 붙은 조각은 단계가 아니다 — 급여 매뉴얼의 경력증명서 서식."""
        text = "서식 ⇨ 경력증명서 발급 전 ⇨ 경력증명서 제출 교육공무직원"
        practice = refine.build_practice({"practice_text": text}, seed={"items": []})
        self.assertFalse(practice["confidence"] in ("high", "low") and practice.get("steps"))


class RemoteDisconnectedTest(unittest.TestCase):
    """전북교육청처럼 응답 없이 끊는 서버 — 원인이 로그·관리자 화면에 남아야 한다(2026-12-06)."""

    def test_remote_disconnect_is_wrapped_with_reason(self):
        import http.client as http_client
        from unittest import mock

        from edu_data import http as edu_http

        class FakeOpener:
            def open(self, request, timeout=None):
                raise http_client.RemoteDisconnected("Remote end closed connection without response")

        with mock.patch.object(edu_http, "_OPENER", FakeOpener()), mock.patch.object(edu_http.time, "sleep", lambda *_: None):
            with self.assertRaises(edu_http.ApiError) as caught:
                edu_http.get_text("https://www.jbe.go.kr/office/board/list.jbe?boardId=BBS_0000191", retries=1)
        message = str(caught.exception)
        self.assertIn("서버가 연결을 끊었습니다", message)
        self.assertIn("RemoteDisconnected", message)
        self.assertIn("jbe.go.kr", message)
