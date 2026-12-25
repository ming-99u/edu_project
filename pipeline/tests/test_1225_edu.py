"""2026-12-25 점검 — 문장형 제목 다듬기 · 붙여 쓴 제목 띄어쓰기 · content_hash 는 원문 제목 기준.

* pen_job:1187431·1187432 게시판 제목이 "…재공고입니다."·붙여쓰기 그대로 목록 카드·API·llms 에 나갔다.
  plain_title 이 문장 꼬리(입니다. 등)를 떼고, 붙여 쓴 제목만 최소한으로 띄어 쓴다.
* content_hash 가 화면용 name(다듬은 제목)을 넣으면 제목 규칙이 바뀌거나 DB 행을 되돌릴 때
  해시가 달라진다 — 원문 제목(extra.title_raw or name)으로 계산한다.
"""

from __future__ import annotations

import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import pipeline, plain  # noqa: E402
from edu_data.models import NormalizedProgram  # noqa: E402

RAW_1187431 = "2027학년도부산예술중학교2차계약제교원선발공고(예술교과-미술)_재공고입니다."
RAW_1187432 = "2027학년도부산예술중학교자유학기제프로그램개인위탁운영자(강사)채용재공고입니다."


def _program(**kwargs) -> NormalizedProgram:
    base = dict(
        source="pen_job",
        source_id="1187431",
        name="2027학년도 ○○중학교 기간제교사 채용 공고",
        url="https://www.pen.go.kr/main/na/ntt/selectNttInfo.do?mi=30367&bbsId=2364&nttSn=1187431",
        summary="기간제교사 채용 공고입니다.",
        apply_start="2026-12-24",
        apply_end="2026-12-30",
        deadline="2026-12-30",
    )
    base.update(kwargs)
    return NormalizedProgram(**base)


class PlainTitleSentenceTest(unittest.TestCase):
    def test_sentence_titles_1187431_1187432(self):
        self.assertEqual(
            plain.plain_title(RAW_1187431),
            "2027학년도 부산예술중학교 2차 계약제교원 선발 공고(예술교과-미술) 재공고",
        )
        self.assertEqual(
            plain.plain_title(RAW_1187432),
            "2027학년도 부산예술중학교 자유학기제 프로그램 개인위탁 운영자(강사) 채용 재공고",
        )
        for raw in (RAW_1187431, RAW_1187432):
            out = plain.plain_title(raw)
            self.assertNotIn("입니다", out, "문장 꼬리(입니다.)는 떼어 낸다")
            self.assertTrue(out.endswith("재공고"), "재공고는 꼬리표로 잘라 내지 않는다")

    def test_sentence_tail_alone(self):
        self.assertEqual(plain.plain_title("2026년 12월 28일 연수 자료 안내입니다."), "2026년 12월 28일 연수 자료")
        self.assertEqual(plain.plain_title("2027년 시민도서관 평생학습프로그램 공개모집 공고"), "2027년 시민도서관 평생학습프로그램 공개모집")

    def test_spaced_titles_untouched(self):
        # 이미 띄어 쓴 제목은 건드리지 않는다 — "년도" 분리·이미 있는 낱말 사이 공백 없음
        unchanged = [
            "2026년도 공무원 맞춤형 복지제도 운영계획",
            "2027학년도 ○○고 기간제교사 채용 공고(국어1, 공통사회1, 미술1, 보건1)",
            "2027학년도 부산수영중학교 자유학기제 개인위탁 운영자 채용",
            "부산광역시립시민도서관 2027년도 고문헌실 운영 전문인력(일본어 전문가) 채용 변경공고(긴급)",
            "2026년 공무원 맞춤형복지제도 운영계획",
        ]
        for title in unchanged:
            self.assertEqual(plain.plain_title(title), title, title)

    def test_glued_keeps_short_units(self):
        # "1차시"는 "1차 시"로 쪼개지 않는다
        self.assertEqual(
            plain.plain_title("2027학년도부산예술중학교 시간강사 채용 1차시 공고입니다"),
            "2027학년도 부산예술중학교 시간강사 채용 1차시",
        )


class ContentHashRawTitleTest(unittest.TestCase):
    def test_round_trip_keeps_hash(self):
        program = _program(name="2026년 맞춤형복지제도 운영계획(안) 송부")
        row = pipeline.program_to_row(program)
        self.assertEqual(row["name"], "2026년 맞춤형복지제도 운영계획")
        self.assertEqual(row["extra"]["title_raw"], "2026년 맞춤형복지제도 운영계획(안) 송부")
        back = pipeline.row_to_program(row)
        self.assertEqual(
            back.content_hash(),
            program.content_hash(),
            "DB 행을 되돌린 글의 해시는 원문 제목 기준 그대로여야 한다",
        )
        self.assertEqual(back.content_hash(), row["content_hash"])

    def test_plain_rule_change_does_not_change_hash(self):
        program = _program(name=RAW_1187431)
        before = pipeline.program_to_row(program)["content_hash"]
        with mock.patch.object(plain, "plain_title", lambda value: "다른 제목 규칙 결과"):
            row = pipeline.program_to_row(program)
            self.assertEqual(row["name"], "다른 제목 규칙 결과")
            self.assertEqual(row["content_hash"], before, "제목 다듬기 규칙이 바뀌어도 해시는 그대로")

    def test_raw_title_is_hashed(self):
        plain_name = _program(name=RAW_1187431).content_hash()
        with_raw = _program(name="제목", extra={"title_raw": RAW_1187431}).content_hash()
        self.assertEqual(plain_name, with_raw)
        self.assertNotEqual(_program(name="완전히 다른 원문 제목").content_hash(), plain_name)


if __name__ == "__main__":
    unittest.main()
