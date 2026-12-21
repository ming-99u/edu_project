"""공문체 다듬기 · 2차 가공 규칙 스위치 · 첨부 빈 배열 가드."""

from __future__ import annotations

import unittest

from edu_data import pipeline, plain, refine


class PlainTest(unittest.TestCase):
    def test_titles(self):
        cases = {
            "2026년 맞춤형복지제도 운영계획(안) 송부": "2026년 맞춤형복지제도 운영계획",
            "교직원 맞춤형복지 단체보험 청구 안내에 관한 건": "교직원 맞춤형복지 단체보험 청구",
            "2026년 교육공무직원 맞춤형복지 업무처리 지침 및 배정 업무 처리사항 안내": "2026년 교육공무직원 맞춤형복지 업무처리 지침 및 배정 업무 처리사항",
            "노사정책과 자료실 알림": "노사정책과 자료실",
            "2026학년도 ○○고 기간제교사 채용 공고": "2026학년도 ○○고 기간제교사 채용",
        }
        for raw, expected in cases.items():
            self.assertEqual(plain.plain_title(raw), expected)

    def test_title_keeps_short(self):
        self.assertEqual(plain.plain_title("안내"), "안내", "꼬리표를 떼면 너무 짧아지는 제목은 원문 그대로")

    def test_title_keeps_reannouncement_word(self):
        # 2026-12-21: "재공고"의 "공고"만 떼어 "…채용 재"가 됐다
        raw = "학교법인 인산학원(동성초등학교) 사무직원(교육행정 9급) 채용 재공고"
        self.assertEqual(plain.plain_title(raw), raw)
        self.assertEqual(
            plain.plain_title("2027학년도 ○○고 시간강사 채용 재안내"),
            "2027학년도 ○○고 시간강사 채용 재안내",
        )
        # 꼬리 꼬리표(송부)는 재공고를 남긴 채로 떼는 기존 동작 유지
        self.assertEqual(plain.plain_title("2027학년도 ○○고 채용 재공고 송부"), "2027학년도 ○○고 채용 재공고")

    def test_title_drops_bracket_enumerations(self):
        # 2026-12-17: 공고 제목에 붙은 [과목 10개 나열] 이 98자 그대로 메타 제목·H1 이 됐다
        raw = (
            "2027학년도 대동고등학교 기간제 교사 채용 공고"
            "[수학,지리,일반사회·윤리 ·공통사회,화학,지구과학,체육,음악,정보,특수,영어(윈아휴직 대체)]"
        )
        self.assertEqual(plain.plain_title(raw), "2027학년도 대동고등학교 기간제 교사 채용")
        self.assertEqual(plain.plain_title("2026학년도 기간제 교원 채용 [국어·수학·영어]"), "2026학년도 기간제 교원 채용")
        # 짧은 꼬리표 대괄호는 남긴다
        self.assertEqual(plain.plain_title("2026년 맞춤형복지 안내 [공고]"), "2026년 맞춤형복지 안내 [공고]")

    def test_sentences(self):
        self.assertEqual(plain.plainify("1점은 1천원에 상당하는 것으로 봄"), "1점 = 1천원")
        self.assertEqual(plain.plainify("제출서류를 갖추어 제출하여 주시기 바랍니다."), "제출서류를 갖추어 제출해 주세요.")
        self.assertEqual(plain.plainify("금년도 예산 범위에서 지원한다."), "올해 예산 범위에서 지원한다.")
        self.assertEqual(plain.plainify("귀 기관에서는 협조하여 주시기 바랍니다."), "소속 기관에서는 협조해 주세요.")
        self.assertEqual(plain.plainify("차년도 계획"), "다음 연도 계획")

    def test_labels(self):
        self.assertEqual(plain.plainify("예시) 지원금액: 50,000,000원"), "지원금액: 50,000,000원")
        self.assertEqual(plain.plainify("☞ 제출서류를 확인하세요"), "제출서류를 확인하세요")
        self.assertEqual(plain.plainify("1. 신청서 제출"), "신청서 제출")

    def test_empty(self):
        self.assertEqual(plain.plainify(""), "")
        self.assertEqual(plain.plain_title(None), "")


class DisplayTextTest(unittest.TestCase):
    """첨부 글자 → 화면에 올릴 글 — 파일명·목차·쪽번호·표 조각을 걷어내고 문장 경계에서 끊는다."""

    TEXT = """[★2026년 지침(누리집).pdf]
차 례
Ⅰ. 적용 대상 ···································· 1
Ⅱ. 복지점수 ···································· 5
- 1 -
Ⅰ. 적용 대상
❍ 충청북도교육감 소속 공무원
❍ 사립 중·고·특수학교 교직원(교원, 사무직원)
적용기간: 2026. 1. 1.~12. 31.
| 구분 | 내용 |
복지점수는 당해 연도에만 사용할 수 있고 다음 연도로 이월되지 않습니다.
가입 제한 | 지급 제한 | 중 복 보 상
Ⅲ. 복지점수
- 2 -
기본복지점수는 1,000점을 일률 배정하고, 가족복지점수는 배우자 100점·자녀 첫째 50점을 더합니다.
"""

    def test_strips_file_name_toc_and_page_numbers(self):
        text = plain.display_text(self.TEXT)
        self.assertNotIn(".pdf]", text)
        self.assertNotIn("····", text)
        self.assertNotIn("- 1 -", text)
        self.assertNotIn("|", text, "표 행은 문장으로 풀거나 버린다")
        self.assertIn("적용 대상", text)
        self.assertIn("1,000점", text)

    def test_blocks_keep_headings_bullets_paragraphs(self):
        kinds = [kind for kind, _ in plain.display_blocks(self.TEXT)]
        self.assertIn("heading", kinds)
        self.assertIn("bullet", kinds)
        self.assertIn("para", kinds)

    def test_limit_cuts_at_sentence_boundary(self):
        long_text = "\n".join(f"{i}번째 문장은 이렇게 이어집니다. 다음 문장도 계속 이어집니다." for i in range(80))
        text = plain.display_text(long_text, limit=400)
        self.assertLessEqual(len(text), 420)
        self.assertTrue(text.endswith("…") or text.endswith("."), text[-40:])

    def test_one_line_dump_is_split_again(self):
        """문단 구분이 사라져 한 줄에 8,000자가 들어 있는 옛 본문도 절·불릿 표시에서 다시 나눈다."""
        text = (
            "[★2026년 지침(2025.09.누리집).pdf] 2026년 지침 차 례 Ⅰ. 관련 근거 ········· 1 "
            "Ⅱ. 기본 방침 ········· 1 - 1 - Ⅰ 관련 근거 ❍ 「지방공무원 복무규정」 제2조, 제3조 "
            "Ⅱ 기본 방침 ❍ 대국민 행정서비스에 차질이 없는 범위 내에서 시행한다. "
            "❍ 유연근무 이용자에 대한 불이익을 금지한다."
        )
        blocks = plain.display_blocks(text)
        self.assertGreaterEqual(len(blocks), 3, blocks)
        body = plain.display_text(text)
        self.assertNotIn(".pdf]", body)
        self.assertNotIn("····", body)
        self.assertNotIn("- 1 -", body)
        self.assertIn("복무규정", body)

    def test_empty_and_table_only(self):
        self.assertEqual(plain.display_text(""), "")
        self.assertEqual(plain.display_text("[x.hwp]\n- 1 -\n1\n2\n"), "")


class RulesTest(unittest.TestCase):
    def test_defaults(self):
        rules = refine.parse_rules(None)
        self.assertEqual(rules.version, "default")
        self.assertTrue(rules.plain_titles)
        self.assertEqual(rules.pitfall_max, 4)

    def test_body_switches(self):
        body = "# 규칙\n\n- plain_titles: false\n- pitfall_max: 2\n- headline_max: 60\n- 모르는 줄: 아무거나"
        rules = refine.parse_rules(body, version="7")
        self.assertEqual(rules.version, "7")
        self.assertFalse(rules.plain_titles)
        self.assertEqual(rules.pitfall_max, 2)
        self.assertEqual(rules.headline_max, 60)

    def test_out_of_range_is_clamped(self):
        rules = refine.parse_rules("- pitfall_max: 999\n- headline_max: 1")
        self.assertEqual(rules.pitfall_max, 10)
        self.assertEqual(rules.headline_max, 40)

    def test_build_guide_applies_title_plain_and_rules_version(self):
        program = {
            "name": "2026년 맞춤형복지제도 운영계획(안) 송부",
            "summary": "",
            "attachment_text": "2026년 맞춤형복지제도 운영계획(안) 송부\n적용 대상: 교육감 소속 공무원\n복지점수 1점은 1천원에 상당하는 것으로 봄",
            "attachments": [],
        }
        guide = refine.build_guide(program)
        self.assertEqual(guide["headline"].split(" — ")[0], "2026년 맞춤형복지제도 운영계획")
        self.assertEqual(guide["title_raw"], program["name"])
        self.assertEqual(guide["rules_version"], "default")
        self.assertEqual(guide["quick"]["amount"], "복지점수 1점 = 1천원")

        guide2 = refine.build_guide(program, rules=refine.parse_rules("- plain_titles: false", version="custom"))
        self.assertIn("송부", guide2["headline"])
        self.assertEqual(guide2["rules_version"], "custom")


class PayloadGuardTest(unittest.TestCase):
    def test_empty_attachments_are_not_sent(self):
        row = {"id": "a:1", "source": "a", "source_id": "1", "name": "제목", "attachments": [], "attachment_meta": []}
        payload = pipeline.upsert_payload(row)
        self.assertNotIn("attachments", payload, "빈 배열을 보내면 DB 의 기존 첨부를 덮어쓴다")
        self.assertNotIn("attachment_meta", payload)

    def test_attachments_are_sent_when_present(self):
        row = {
            "id": "a:1",
            "source": "a",
            "source_id": "1",
            "name": "제목",
            "attachments": [{"name": "x.hwpx", "url": "https://x/y.hwpx"}],
            "attachment_meta": [{"name": "x.hwpx", "chars": 100}],
        }
        payload = pipeline.upsert_payload(row)
        self.assertEqual(payload["attachments"][0]["name"], "x.hwpx")
        self.assertEqual(payload["attachment_meta"][0]["chars"], 100)

    def test_row_name_is_plain_but_hash_keeps_raw(self):
        from edu_data.models import NormalizedProgram

        program = NormalizedProgram(source="a", source_id="1", name="2026년 맞춤형복지제도 운영계획(안) 송부")
        row = pipeline.program_to_row(program)
        self.assertEqual(row["name"], "2026년 맞춤형복지제도 운영계획")
        self.assertEqual(row["extra"]["title_raw"], program.name)
        self.assertEqual(row["content_hash"], program.content_hash(), "content_hash 는 원문 제목 기준 그대로")


if __name__ == "__main__":
    unittest.main()
