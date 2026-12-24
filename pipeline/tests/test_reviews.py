"""블로그 후기 → 교직원 1인칭 팁 각색·검증 (네트워크 없이)."""

from __future__ import annotations

import datetime as dt
import unittest
from unittest import mock

from edu_data import reviews
from edu_data.reviews import TOPICS, ReviewTopic, collect_topic, topic_of

BLOG = """
안녕하세요! 오늘은 교직원 맞춤형복지 포인트 신청 후기를 남겨볼게요 :)
이웃추가와 공감은 큰 힘이 됩니다. 블로그 이웃분들 감사합니다.

작년 3월에 학교 행정실에서 맞춤형복지 신청하라고 안내를 받았습니다.
처음에는 복지점수가 뭔지 몰라서 담당 선생님께 계속 물어봤어요.
포털에 로그인해서 복지점수 조정 메뉴를 눌렀더니 제 배정 점수가 1,050점으로 떠 있었습니다.
배우자와 아이 둘을 등록하니 가족점수 250점이 더 붙었습니다.
자율항목은 12월 15일까지 청구해야 하고, 안 쓰면 다음 해로 넘어가지 않는다고 합니다.
온누리상품권으로 10만원어치를 먼저 결제하고 영수증을 올렸더니 사흘 만에 입금됐어요.
서류는 영수증 캡처만 있으면 되고, 결재는 행정실 담당자가 처리해 주셨습니다.

다음 글에서 단체보험 청구 후기도 올릴게요. 방문해 주셔서 감사합니다!
"""

INSURANCE_BLOG = """
오늘은 교육청 단체보험 청구 방법을 정리해 보겠습니다.

아이가 여름에 입원해서 단체보험 청구를 처음 해봤습니다.
진단서와 영수증을 챙겨서 학교 행정실에 제출했더니 보험사로 넘겨 주셨어요.
청구하고 2주쯤 뒤에 43만원이 입금됐습니다.
실손은 본인이 가입한 민간보험과 같이 청구할 수 있다고 안내받았습니다.
청구서식은 교육청 홈페이지 자료실에서 내려받았고, 위임장도 함께 냈습니다.

블로그 이웃분들께 도움이 되면 좋겠습니다. 공감 부탁드려요!
"""


class RewriteTest(unittest.TestCase):
    def setUp(self):
        self.topic = topic_of("welfare-points")

    def test_rewrite_has_no_blog_traces(self):
        tip = reviews.rewrite_tip(BLOG, self.topic, seed="https://m.blog.naver.com/a/1")
        self.assertEqual(tip["confidence"], "rule")
        self.assertIn(tip["voice"], reviews._VOICES)
        for word in ("블로그", "이웃", "공감", "포스팅", "요약", "출처", "http", "안녕하세요"):
            self.assertNotIn(word, tip["body"], f"{word} 가 남으면 안 된다")
        self.assertGreaterEqual(len(tip["body"]), 60)
        self.assertLessEqual(len(tip["headline"]), 60)
        self.assertEqual(reviews.validate_tip(tip, source_text=BLOG), [])

    def test_rewrite_keeps_experience_facts(self):
        tip = reviews.rewrite_tip(BLOG, self.topic, seed="seed-1")
        # 경험 숫자·값은 옮겨 적되 문장은 새로 쓴다
        self.assertTrue(any(value in tip["body"] for value in ("1,050", "250", "12월 15일", "온누리")))
        self.assertNotIn("작년 3월에 학교 행정실에서 맞춤형복지 신청하라고 안내를 받았습니다.", tip["body"])

    def test_voice_varies_by_seed(self):
        voices = {reviews.rewrite_tip(BLOG, self.topic, seed=f"seed-{i}")["voice"] for i in range(12)}
        self.assertGreaterEqual(len(voices), 2, "말투가 하나로 고정되면 서로 다른 사람 글로 안 보인다")
        bodies = {reviews.rewrite_tip(BLOG, self.topic, seed=f"s{i}")["body"] for i in range(6)}
        self.assertGreaterEqual(len(bodies), 3, "같은 주제라도 문장이 달라야 한다")

    def test_insurance_topic(self):
        tip = reviews.rewrite_tip(INSURANCE_BLOG, topic_of("group-insurance"), seed="ins-1")
        self.assertEqual(reviews.validate_tip(tip, source_text=INSURANCE_BLOG), [])
        self.assertTrue(any(value in tip["body"] for value in ("43만원", "2주", "진단서")))

    def test_validate_rejects_blog_words_and_copies(self):
        bad = {"headline": "블로그 요약", "body": "블로그에서 보고 정리했어요. " * 4}
        problems = reviews.validate_tip(bad)
        self.assertTrue(any("블로그" in p for p in problems))
        copied = {"headline": "맞춤형복지", "body": "포털에 로그인해서 복지점수 조정 메뉴를 눌렀더니 제 배정 점수가 1,050점으로 떠 있었습니다."}
        problems = reviews.validate_tip(copied, source_text=BLOG)
        self.assertTrue(any("그대로" in p for p in problems))

    def test_validate_requires_first_person(self):
        problems = reviews.validate_tip({"headline": "맞춤형복지 점수", "body": "복지점수는 매년 1월에 배정되며 12월까지 사용한다. 자율항목은 12월 15일까지 청구한다. 미사용 점수는 이월되지 않는다."})
        self.assertTrue(any("1인칭" in p for p in problems) or any("공문체" in p for p in problems))


class CollectTest(unittest.TestCase):
    def test_collect_filters_and_reads(self):
        topic = topic_of("welfare-points")

        def fake_search(query, display=10):
            return [
                {"title": "맞춤형복지 포인트 후기", "link": "https://blog.naver.com/aaa/1", "description": "", "blogger": "aaa", "postdate": "20260301"},
                {"title": "협찬 받은 복지 후기", "link": "https://blog.naver.com/bbb/2", "description": "협찬", "blogger": "bbb", "postdate": "20260301"},
                {"title": "2020년 옛날 글", "link": "https://blog.naver.com/ccc/3", "description": "", "blogger": "ccc", "postdate": "20200101"},
                {"title": "무관한 글", "link": "https://blog.naver.com/ddd/4", "description": "", "blogger": "ddd", "postdate": "20260301"},
            ]

        def fake_fetch(url, max_chars=3500):
            if "ddd" in url:
                return {"url": url, "text": "오늘 날씨가 좋아서 산책을 했다. 점심은 김치찌개를 먹었다. 저녁에는 책을 읽었다.", "chars": 60}
            return {"url": url, "text": BLOG, "chars": len(BLOG)}

        found = collect_topic(topic, today=dt.date(2026, 12, 2), search=fake_search, fetch=fake_fetch)
        self.assertEqual(found["searched"], 4)
        urls = [c["url"] for c in found["candidates"]]
        self.assertEqual(len(urls), 1, "협찬·2년 넘은 글·무관한 글은 빠진다")
        self.assertIn("aaa", urls[0])
        reasons = " ".join(item["reason"] for item in found["excluded"])
        self.assertIn("협찬", reasons)
        self.assertIn("2년", reasons)
        self.assertIn("무관", reasons)

    def test_pick_program(self):
        topic = topic_of("welfare-points")
        programs = [
            {"id": "a:1", "name": "2026년 맞춤형복지제도 운영계획", "attachment_text": "복지점수"},
            {"id": "a:2", "name": "연가보상 안내", "attachment_text": "연가"},
        ]
        self.assertEqual(reviews.pick_program(topic, programs)["id"], "a:1")
        self.assertIsNone(reviews.pick_program(topic, [{"id": "b:1", "name": "체육대회"}]))
        self.assertEqual(reviews.pick_program(topic_of("annual-leave"), programs)["id"], "a:2")

    def test_build_review_hides_nothing_but_source_fields(self):
        topic = topic_of("welfare-points")
        item = {"title": "맞춤형복지 후기", "link": "https://blog.naver.com/aaa/1", "postdate": "20260301"}
        tip = reviews.rewrite_tip(BLOG, topic, seed="x")
        row = reviews.build_review(topic=topic, item=item, text=BLOG, tip=tip, program={"id": "a:1", "name": "운영계획", "slug": "a-1"})
        self.assertEqual(row["source_key"], reviews.source_key(item["link"]))
        self.assertEqual(row["program_id"], "a:1")
        self.assertEqual(row["source_date"], "2026-03")
        self.assertNotIn("source_url", {k for k in row if k in ("headline", "body")})
        self.assertTrue(row["headline"] and row["body"])

    def test_topics_cover_brief(self):
        codes = {t.code for t in TOPICS}
        for needed in ("welfare-points", "group-insurance", "long-service-leave", "study-leave", "annual-leave", "childcare-hours", "fixed-term"):
            self.assertIn(needed, codes)


class QualityGateTest(unittest.TestCase):
    """2026-12-04 품질 게이트 — 주제 일치·원문 재사용·제목 중복·어미 사전."""

    def test_relevant_needs_core_keyword(self):
        # 건강가정사 글은 '복지'·'신청' 같은 넓은 낱말은 있어도 주제 핵심 낱말이 없다
        text = "건강가정사 자격 취득방법과 학점은행제 준비 과정을 정리해 봤습니다. 복지 분야 취업을 준비하며 신청했습니다."
        self.assertFalse(reviews.relevant(topic_of("fixed-term"), "건강가정사 자격 취득방법", text))
        self.assertTrue(reviews.relevant(topic_of("fixed-term"), "기간제교원 복지", "기간제교원 맞춤형복지 신청 후기입니다."))

    def test_unrelated_source_is_blocked(self):
        topic = topic_of("fixed-term")
        text = "건강가정사 자격 취득방법, 그리고 학점은행제 준비 과정까지 자세히 알아보겠습니다. 복지 분야 신청은 학점은행제로 준비했어요."
        tip = {
            "topic": topic.code,
            "headline": "기간제교원 복지 — 신청할 때 챙긴 것",
            "body": "기간제교원 복지 때문에 찾아본 것들 적어둠. 건강가정사 자격 취득방법을 알아봤음. 금액·기한은 공고문 재확인 권장.",
        }
        problems = reviews.validate_tip(tip, source_text=text, source_title="건강가정사 자격 취득방법")
        self.assertTrue(any("주제와 무관한 원문" in p for p in problems), problems)

    def test_topic_source_passes(self):
        tip = {
            "topic": "study-leave",
            "headline": "학습휴가 — 신청할 때 챙긴 것",
            "body": "학습휴가 때문에 찾아본 것들 적어둠. 결재를 올리고 이틀 만에 승인됐음. 서류는 학교 행정실에서 미리 챙겨 두면 편함. 금액·기한은 공고문 재확인 권장.",
        }
        problems = reviews.validate_tip(tip, source_text="학습휴가 신청 후기입니다. 결재 올리고 이틀 만에 승인받았어요.", source_title="학습휴가 써봤어요")
        self.assertEqual(problems, [])

    def test_endings_are_caught(self):
        problems = reviews.ending_problems("학습휴가 — 서류부터 확인", "학습휴가는 연가 일수에서 차감되지 않어요. 눈치를 봐야 하는 현실이 지목됐음.")
        self.assertTrue(any("않어요" in p for p in problems), problems)
        self.assertTrue(any("기사체" in p for p in problems), problems)
        self.assertEqual(reviews.ending_problems("학습휴가 — 신청", "학습휴가를 신청해서 다녀왔어요. 결재는 하루 만에 났어요."), [])

    def test_headline_duplicate_is_blocked(self):
        existing = [{"source_key": "aaa", "headline": "학습휴가 — 서류부터 확인", "topic": "study-leave", "program_id": "p:1"}]
        row = {
            "topic": "study-leave",
            "source_key": "bbb",
            "headline": "학습휴가 — 서류부터 확인",
            "program_id": "p:2",
            "body": "학습휴가를 신청하면서 준비서류를 먼저 챙겼어요. 결재는 행정실에서 처리해 주셨어요.",
        }
        problems = reviews.validate_tip(row, existing=existing)
        self.assertTrue(any("제목이 이미 있음" in p for p in problems), problems)

    def test_same_source_key_other_program_is_blocked(self):
        existing = [{"source_key": "same-key", "headline": "학습휴가 — 서류부터 확인", "topic": "study-leave", "program_id": "p:1"}]
        row = {
            "topic": "study-leave",
            "source_key": "same-key",
            "headline": "학습휴가 — 절차 한 번에 정리",
            "program_id": "p:2",
            "body": "학습휴가를 신청하면서 준비서류를 먼저 챙겼어요. 결재는 행정실에서 처리해 주셨어요.",
        }
        problems = reviews.validate_tip(row, existing=existing)
        self.assertTrue(any("재사용" in p for p in problems), problems)
        # 같은 주제·같은 공고로 다시 쓰는 것은 갱신이라 막지 않는다
        row["program_id"] = "p:1"
        self.assertFalse(any("재사용" in p for p in reviews.validate_tip(row, existing=existing)))

    def test_headlines_vary_by_seed(self):
        topic = topic_of("study-leave")
        text = (
            "학습휴가를 처음 신청해 봤어요. 학교 행정실에 문의해서 서류를 먼저 챙겼고, "
            "결재는 담당 선생님이 올려 주셨어요. 다녀와서 보니 학기 중보다 방학이 편했어요. "
            "준비서류와 순서를 미리 알았으면 덜 헤맸을 것 같아요. 신청 전에 결재선도 확인하세요."
        )
        headlines = {reviews.rewrite_tip(text, topic, seed=f"s{i}")["headline"] for i in range(24)}
        self.assertGreaterEqual(len(headlines), 3, headlines)

    def test_audit_rows_flags_bad_ones(self):
        rows = [
            {"id": "1", "topic": "study-leave", "headline": "학습휴가 — 서류부터 확인", "body": "학습휴가는 연가에서 차감되지 않어요. 신청은 결재로 끝났어요.", "source_title": "학습휴가 후기"},
            {"id": "2", "topic": "study-leave", "headline": "학습휴가 — 서류부터 확인", "body": "학습휴가를 신청해서 다녀왔어요. 결재는 하루 만에 났어요.", "source_title": "학습휴가 신청"},
        ]
        audited = reviews.audit_rows(rows)
        self.assertTrue(any("않어요" in p for p in audited[0]["problems"]))
        self.assertTrue(any("제목이 겹침" in p for p in audited[1]["problems"]))
        self.assertFalse(audited[1]["problems"] and any("않어요" in p for p in audited[1]["problems"]))


class MixedTopicTest(unittest.TestCase):
    """한 공고문에 여러 제도가 적혀 있어도 팁은 **한 주제** 이야기여야 한다 (2026-12-13).

    pen-hr-1180538(부산 장기재직휴가) 하단에 '배우자 출산휴가'가 섞인 장기재직휴가 팁과,
    '장기재직휴가'를 말하는 연가 팁이 붙어 있었다. 복무 지침 하나에 연가·육아휴직·장기재직이
    같이 적혀 있어서 주제 낱말이 첨부에 있는지만 보면 걸러지지 않는다.
    """

    BLOG = (
        "장기재직휴가를 처음 신청해서 다녀왔어요. 근속 20년이 넘어서 5일이 나왔어요.\n"
        "특히 배우자 출산휴가는 출산일과 분할 사용 횟수, 사용 기한에 관한 규정이 따로 있으니 확인하세요.\n"
        "결재는 학교 행정실에서 올려 주셨고 사흘 만에 승인됐어요.\n"
    )

    def test_other_topic_sentence_is_dropped(self):
        tip = reviews.rewrite_tip(self.BLOG, topic_of("long-service-leave"), seed="s1")
        self.assertNotIn("출산휴가", tip["body"], tip["body"])
        self.assertTrue(any(word in tip["body"] for word in ("장기재직", "재직휴가")), tip["body"])
        self.assertEqual(reviews.validate_tip(tip), [])

    def test_mixed_tip_is_blocked(self):
        tip = {
            "topic": "long-service-leave",
            "headline": "장기재직휴가 — 기한 놓치지 않으려고",
            "body": "장기재직휴가, 처음엔 막막했는데 해보니 별거 아니더라. 특히 배우자 출산휴가는 출산일과 분할 사용 횟수에 관한 규정이 있으므로 확인하는 게 좋더라.",
        }
        problems = reviews.validate_tip(tip)
        self.assertTrue(any("다른 제도" in p for p in problems), problems)

    def test_annual_tip_about_long_service_is_blocked(self):
        tip = {
            "topic": "annual-leave",
            "headline": "연가·연가보상 — 5일 이야기",
            "body": "연가·연가보상, 처음엔 막막했는데 해보니 별거 아니더라. 이번에 5일 장기재직휴가를 사용했더라.",
        }
        self.assertTrue(any("다른 제도" in p for p in reviews.subject_problems(topic_of("annual-leave"), tip["headline"], tip["body"])))

    def test_own_topic_sentence_with_other_word_is_kept(self):
        """'학습휴가는 연가 일수에서 차감되지 않아요' 는 학습휴가 팁에 맞는 문장이다."""
        self.assertIsNone(reviews.off_topic("학습휴가는 연가 일수에서 차감되지 않아요.", topic_of("study-leave")))
        self.assertEqual(
            reviews.subject_problems(
                topic_of("study-leave"),
                "학습휴가 — 일수 계산이 관건",
                "학습휴가는 연가 일수에서 차감되지 않아요. 결재는 하루 만에 났어요.",
            ),
            [],
        )

    def test_pick_program_needs_topic_in_title(self):
        topic = topic_of("annual-leave")
        # 첨부(복무 지침)에 '연가'가 있어도 제목이 다른 제도 공고면 붙이지 않는다
        programs = [{"id": "pen_hr:1", "name": "부산광역시교육청 장기재직휴가 운영 지침", "attachment_text": "연가 연가보상 복무 육아휴직"}]
        self.assertIsNone(reviews.pick_program(topic, programs))
        programs.append({"id": "pen_hr:2", "name": "2026년 연가보상비 지급 안내", "attachment_text": "연가보상"})
        self.assertEqual(reviews.pick_program(topic, programs)["id"], "pen_hr:2")

    def test_closings_vary(self):
        """같은 화면에 붙은 팁들의 마지막 문장이 같으면 템플릿 티가 난다 — seed 로 갈린다."""
        topic = topic_of("long-service-leave")
        bodies = {reviews.rewrite_tip(self.BLOG, topic, seed=f"c{i}")["body"] for i in range(24)}
        tails = {body.rsplit(" ", 2)[-2:] and body.split(". ")[-1] for body in bodies}
        self.assertGreaterEqual(len(tails), 2, tails)


class NaverSpecTest(unittest.TestCase):
    """NAVER API HUB 스펙(2027-01-25 16:00 KST~): display 최대 20 — 넘으면 오류, sort=date 없음."""

    def _params(self, **kwargs):
        seen: dict = {}

        def fake_get_json(url, params=None, **rest):
            seen.update(params or {})
            return {"items": []}

        with mock.patch.object(reviews.http, "get_json", fake_get_json), mock.patch.object(
            reviews, "_credentials", return_value=("id", "secret")
        ):
            reviews.search_blog("맞춤형복지 포인트 신청 후기", **kwargs)
        return seen

    def test_display_capped_at_20_and_sort_sim(self):
        seen = self._params(display=50, sort="date")
        self.assertEqual(seen["display"], 20)
        self.assertEqual(seen["sort"], "sim")
        self.assertNotIn("start", seen)

    def test_default_display_unchanged(self):
        seen = self._params()
        self.assertEqual(seen["display"], 10)
        self.assertEqual(seen["sort"], "sim")


if __name__ == "__main__":
    unittest.main()
