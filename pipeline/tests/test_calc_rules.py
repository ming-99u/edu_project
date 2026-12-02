"""계산기 기준값(calc_rules) — 지침 글에서 배정 점수 뽑기·적용 판단·DB 쓰기.

실제 교육청 지침 문장을 그대로 넣는다 — 정규식이 표·요약표에서 다른 숫자를 집으면
계산기가 틀린 값을 자신 있게 보여 주기 때문이다.
"""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import calc_rules  # noqa: E402

# 서울특별시교육청 「2026년도 공무원 맞춤형복지 업무처리 지침」 (2026-12-02 수집본)
SEOUL_TEXT = """
2. 기본복지점수
❍ 맞춤형복지 제도의 적용 대상자에게 일률적 1,100점을 배정
3. 변동복지점수
1) 근속복지점수
❍ 2026년 1월 1일을 기준으로 산정되는 근무연수에, 0~10년차에겐 일괄 100점을 배정하고, 11년차부터 10점씩 누적하여 최고 35년까지 350점을 배정
2) 신규입직축하·저경력자 특별포인트
- (신 규) 2026년 연도 중 신규임용자 50P
- (저경력) 5년차 이하 저경력자 100P(2022년~2026년 신규임용 대상)
3) 가족복지점수
- 배우자를 포함하여 4인 이내의 부양가족에 한정하되, 자녀의 경우에는 부양가족의 수가 4인을 초과하더라도 모두 지급함
❍ 배정점수
- 배우자: 200점, 부양가족(부모, 형제 등): 1인당 100점
- 자녀: 첫째 100점, 둘째 200점, 셋째부터 1인당 300점
4) 출산축하복지점수
- 자녀 1인당: 첫째 1,000점, 둘째 2,000점, 셋째 이상 3,000점
1) 건강검진
‣ 개인 건강검진 주기에 따라 연령제한 없이 격년제로 200점
"""

# 충청북도교육청 「2026년 공무원 맞춤형복지제도 운영계획」 (2026-12-02 수집본)
CHUNGBUK_TEXT = """
2. 복지점수의 부여기준
(단위: 1점=1,000원)
기본 복지점수 | 변동복지점수
근속복지점수 | 가족복지점수 | 추가복지점수
1,000점 일률 배정 | · 근무연수 1년당 10점 - 최고 30년까지 300점 배정 | · 배우자: 100점 · 부양가족(부모 등): 50점
· 자녀: 첫째 50점, 둘째 100점 셋째 이상 200점 ✔가족 복지점수 부여 대상자는 가족수당 지급 요건을 충족하여야 함
| ▮ 특별 건강검진비: 200점 - 2026년: 짝수년도 출생자 ▮ 출산축하 - 첫째: 1,000점, 둘째: 2,000점,
가. 기본복지점수: 적용대상자에게 일률적으로 1,000점 배정
배정점수 | ⋅1년당 10점(최고 30년까지 300점 배정)
⋅ 배우자를 포함하여 4인 이내의 부양가족에 한정
⋅ 배우자: 100점, 직계존속: 1인당 50점
⋅ 자녀: 첫째 50점, 둘째 100점, 셋째 이상 1인당 200점
"""

# 충청북도교육청 「2026년 교육공무직원 맞춤형복지제도 운영계획」 — 기본점수만 있다
CHUNGBUK_STAFF_TEXT = """
2. 복지점수의 부여기준
구 분 | 점 수 | 비 고
기본복지점수 | 650점
추가 복지 점수 | 특별 건강검진비 | 200점(격년제)
가. 기본복지점수: 적용대상자에게 일률적으로 650점 배정
"""


def row(**kwargs):
    base = {
        "id": "sen_welfare:1",
        "source": "sen_welfare",
        "name": "2026년 공무원 및 기간제교원 맞춤형복지 업무처리 지침",
        "url": "https://buseo.sen.go.kr/x",
        "region": "서울",
        "posted_at": "2026-03-24",
        "attachment_text": SEOUL_TEXT,
    }
    base.update(kwargs)
    return base


class ExtractTest(unittest.TestCase):
    def test_seoul_full_rule(self):
        values = calc_rules.extract(row())
        self.assertTrue(calc_rules._complete(values))
        self.assertEqual(values["base"], 1100)
        self.assertEqual(values["seniority"], {"flatYears": 10, "flat": 100, "perYearAfter": 10, "max": 350})
        self.assertEqual(
            values["family"],
            {"spouse": 200, "ascendant": 100, "child1": 100, "child2": 200, "child3plus": 300, "maxDependents": 4},
        )
        self.assertEqual(values["extra"]["newHire"], 50)
        self.assertEqual(values["extra"]["lowCareer"][1], 100)
        self.assertEqual(values["extra"]["health"], 200)

    def test_chungbuk_takes_body_not_birth_bonus(self):
        """출산축하(첫째 1,000점)를 첫째 자녀 점수(50점)로 착각하지 않는다."""
        values = calc_rules.extract(row(id="cbe:1", region="충북", name="2026년 공무원 맞춤형복지제도 운영계획", attachment_text=CHUNGBUK_TEXT))
        self.assertEqual(values["base"], 1000)
        self.assertEqual(values["family"]["child1"], 50)
        self.assertEqual(values["family"]["child2"], 100)
        self.assertEqual(values["family"]["child3plus"], 200)
        self.assertEqual(values["seniority"], {"flatYears": 0, "flat": 0, "perYearAfter": 10, "max": 300})
        self.assertEqual(values["extra"]["health"], 200)

    def test_staff_plan_is_partial(self):
        values = calc_rules.extract(
            row(id="cbe:2", region="충북", name="2026년 교육공무직원 맞춤형복지제도 운영계획", attachment_text=CHUNGBUK_STAFF_TEXT)
        )
        self.assertEqual(values["base"], 650)
        self.assertFalse(calc_rules._complete(values), "기본점수만 있는 운영계획은 계산기 규칙이 아니다")

    def test_no_welfare_text_is_not_a_candidate(self):
        self.assertFalse(calc_rules._is_welfare_post(row(name="단체보험 청구 안내", attachment_text="보험금 청구 서류"), {}))


class DetectTest(unittest.TestCase):
    def test_keeps_newest_and_prefers_public_servant_plan(self):
        rows = [
            row(id="sen:staff", name="2026년 교육공무직원 맞춤형복지 업무처리 지침", posted_at="2026-03-24", attachment_text="기본복지점수 800점"),
            row(id="sen:public", posted_at="2026-03-24"),
            row(id="sen:old", name="2025년 공무원 및 기간제교원 맞춤형복지 업무처리 지침", posted_at="2025-03-04"),
        ]
        found = calc_rules.detect_rows(rows)
        self.assertEqual(len(found), 1, "교육청마다 후보 1건")
        self.assertEqual(found[0]["source_program_id"], "sen:public")
        self.assertEqual(found[0]["year"], 2026)

    def test_unknown_region_is_skipped(self):
        self.assertEqual(calc_rules.detect_rows([row(region="전국")]), [])


class PlanTest(unittest.TestCase):
    def candidate(self, **kwargs):
        base = {
            "kind": "welfare",
            "code": "충북",
            "payload": {"base": 1000, "family": {"spouse": 100, "ascendant": 50, "child1": 50}},
            "year": 2026,
            "verified": True,
            "complete": True,
            "staff_only": False,
            "filled": ["base", "family"],
            "source_program_id": "cbe_welfare:1569968",
            "source_label": "2026년 공무원 맞춤형복지제도 운영계획",
            "source_url": "https://cutis.cbe.go.kr/x",
            "updated_by": "pipeline",
        }
        base.update(kwargs)
        return base

    def test_complete_newer_year_is_applied(self):
        planned = calc_rules.plan([self.candidate()], {})
        self.assertEqual(planned[0]["status"], "applied")

    def test_same_year_conflict_waits_for_human(self):
        applied = {"충북": {"year": 2026, "payload": {"base": 999}}}
        planned = calc_rules.plan([self.candidate()], applied)
        self.assertEqual(planned[0]["status"], "pending")
        self.assertIn("사람 확인", planned[0]["reason"])

    def test_same_values_is_applied_idempotently(self):
        payload = {"base": 1000, "family": {"spouse": 100, "ascendant": 50, "child1": 50}}
        planned = calc_rules.plan([self.candidate(payload=payload)], {"충북": {"year": 2026, "payload": payload}})
        self.assertEqual(planned[0]["status"], "applied")

    def test_older_year_and_partial_are_pending(self):
        planned = calc_rules.plan([self.candidate()], {"충북": {"year": 2027, "payload": {}}})
        self.assertEqual(planned[0]["status"], "pending")
        partial = calc_rules.plan([self.candidate(complete=False)], {})
        self.assertEqual(partial[0]["status"], "pending")

    def test_staff_only_never_applied(self):
        planned = calc_rules.plan([self.candidate(staff_only=True)], {})
        self.assertEqual(planned[0]["status"], "pending")
        self.assertIn("교육공무직", planned[0]["reason"])


class FakeDb:
    def __init__(self, results=None):
        self.results = list(results or ["inserted", "unchanged"])
        self.written = []

    def upsert_calc_rule(self, payload):
        self.written.append(payload)
        return self.results.pop(0) if self.results else "unchanged"


class ApplyTest(unittest.TestCase):
    def test_writes_each_candidate_with_status(self):
        db = FakeDb(["inserted", "updated"])
        planned = calc_rules.plan(
            [PlanTest().candidate(), PlanTest().candidate(complete=False, code="경기")],
            {},
        )
        counts = calc_rules.apply_candidates(planned, db, log=lambda *_: None)
        self.assertEqual(counts["inserted"], 1)
        self.assertEqual(counts["updated"], 1)
        self.assertEqual([item["status"] for item in db.written], ["applied", "pending"])
        self.assertEqual(db.written[0]["code"], "충북")
        self.assertEqual(db.written[0]["kind"], "welfare")

    def test_dry_run_writes_nothing(self):
        db = FakeDb()
        planned = calc_rules.plan([PlanTest().candidate()], {})
        counts = calc_rules.apply_candidates(planned, db, dry_run=True, log=lambda *_: None)
        self.assertEqual(db.written, [])
        self.assertEqual(counts["applied"], 1)

    def test_one_failure_does_not_stop_others(self):
        class Flaky(FakeDb):
            def upsert_calc_rule(self, payload):
                if not self.written:
                    self.written.append(payload)
                    raise RuntimeError("HTTP 400")
                return super().upsert_calc_rule(payload)

        logs: list[str] = []
        planned = calc_rules.plan([PlanTest().candidate(), PlanTest().candidate(code="경기")], {})
        counts = calc_rules.apply_candidates(planned, Flaky(), log=logs.append)
        self.assertEqual(counts["errors"], 1)
        self.assertEqual(counts["unchanged"] + counts["applied"], 1)
        self.assertTrue(any("쓰기 실패" in line for line in logs))


if __name__ == "__main__":
    unittest.main()
