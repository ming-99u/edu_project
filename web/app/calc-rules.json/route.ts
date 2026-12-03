import { NextResponse } from "next/server";
import { loadWelfareOffices } from "@/lib/calc-rules";
import { leaveDaysForMonths, LEAVE_BASIS, LEAVE_ASSUMPTIONS, MAX_COMPENSATION_DAYS } from "@/lib/calc-leave";
import { CHILDCARE_BASIS, CHILDCARE_ASSUMPTIONS, CHILDCARE_MAX_AGE, CHILDCARE_MONTHS } from "@/lib/calc-childcare";
import { SITE_NAME, SITE_URL } from "@/lib/site";

/**
 * `/calc-rules.json` — 계산기 기준값을 AI 에이전트가 바로 읽고 인용하는 기계 판독 표.
 *
 * 왜 필요한가
 *  화면(HTML 표)에만 값이 있으면 에이전트가 숫자를 읽기 어렵다. 같은 값을 JSON 으로 공개하고
 *  llms.txt 에서 링크하면 "경기 2026 맞춤형복지 기본 1,050점" 같은 답이 근거 주소와 함께 나온다.
 *  값의 출처는 계산기와 같다 — lib/calc-welfare.ts(코드 기본값) + DB `edu_calc_rules`(수집 지침이 덮은 값).
 *
 * 지키는 것
 *  1) 계산기와 절대 다른 값을 내지 않는다 — 같은 함수(loadWelfareOffices)를 쓴다.
 *  2) verified=false(지침 원문 미확인)를 숨기지 않는다 — 에이전트가 참고값을 확정값으로 인용하지 않게.
 *  3) 배포 때 만든 값을 그대로 준다(ISR 없음 — docs/isr-cache.md). 값 갱신은 재배포가 한다.
 */
export const revalidate = false;

/** 연가 표 — 계산기(leaveDaysForMonths)와 같은 함수로 만든다 */
const LEAVE_TABLE = [
  { from_months: 1, to_months: 11, days: leaveDaysForMonths(6) },
  { from_months: 12, to_months: 35, days: leaveDaysForMonths(12) },
  { from_months: 36, to_months: 47, days: leaveDaysForMonths(36) },
  { from_months: 48, to_months: 59, days: leaveDaysForMonths(48) },
  { from_months: 60, to_months: 71, days: leaveDaysForMonths(60) },
  { from_months: 72, to_months: null, days: leaveDaysForMonths(72) },
];

export async function GET() {
  const offices = await loadWelfareOffices();
  const body = {
    site: SITE_NAME,
    url: `${SITE_URL}/calculator/welfare`,
    description:
      "교원모아 교직원 계산기 기준값 — 교육청별 맞춤형복지 배정 점수(1점 = 1,000원)와 전국 공통 연가·육아시간 기준.",
    how_to_cite:
      "교육청별 맞춤형복지 점수는 verified=true 인 곳만 지침 원문 확인값입니다. verified=false 는 국가 기준 구조의 참고값이니 '참고값'으로 밝혀 인용하세요.",
    welfare: {
      unit: "1점 = 1,000원",
      basis_pages: [`${SITE_URL}/calculator/welfare`, `${SITE_URL}/compare`],
      offices: offices.map((office) => ({
        code: office.code,
        office: office.office,
        year: office.year,
        verified: office.verified,
        base: office.base,
        seniority: office.seniority,
        family: office.family,
        extra: office.extra,
        period: office.period ?? null,
        claim_deadline: office.claimDeadline ?? null,
        note: office.note ?? null,
        basis: office.basis,
      })),
    },
    leave: {
      title: "연가 일수 (전국 공통 법령)",
      basis: LEAVE_BASIS.label,
      basis_url: LEAVE_BASIS.url,
      verified_at: LEAVE_BASIS.verifiedAt,
      table: LEAVE_TABLE,
      addons: {
        similar_career_days: 3,
        next_year_bonus_day: 1,
      },
      max_compensation_days: MAX_COMPENSATION_DAYS,
      notes: LEAVE_ASSUMPTIONS,
      calculator: `${SITE_URL}/calculator/leave`,
    },
    childcare: {
      title: "육아시간",
      basis: CHILDCARE_BASIS.label,
      basis_url: CHILDCARE_BASIS.url,
      verified_at: CHILDCARE_BASIS.verifiedAt,
      max_months: CHILDCARE_MONTHS,
      max_child_age: CHILDCARE_MAX_AGE,
      notes: CHILDCARE_ASSUMPTIONS,
      calculator: `${SITE_URL}/calculator/childcare-time`,
    },
    disclaimer: `${SITE_NAME}는 교육청 공식 사이트가 아닙니다. 배정·지급은 소속 교육청에서 확인하세요.`,
  };
  return NextResponse.json(body, {
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "public, s-maxage=3600, stale-while-revalidate=86400",
    },
  });
}
