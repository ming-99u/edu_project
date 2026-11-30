/**
 * 육아시간 계산 — 「지방공무원 복무규정」 제7조의7⑧(2024-07-02 개정)을 그대로 옮긴 순수 함수.
 *
 *   대상   만 8세 이하 또는 초등학교 2학년 이하 자녀
 *   기간   자녀 1명당 총 36개월 범위
 *   하루   1일 최대 2시간 (1일 근무시간이 4시간 이하인 날은 1시간)
 *
 * 지키는 것
 *  - 법령에 있는 값만 쓴다. 36개월 상한과 하루 2시간을 넘겨 계산하지 않는다.
 *  - 자녀가 이미 대상을 넘겼으면 0이 아니라 "대상 아님"을 돌려준다(0시간으로 보이면 헷갈린다).
 *  - 육아휴직·모성보호시간과 별개라는 점을 화면에 적는다.
 *
 * 이 파일은 import 가 없다(tests/calc-childcare.test.cjs 가 그대로 실행한다).
 * 근거: 지방공무원 복무규정 제7조의7⑧ — https://govbrief.kr/scan/009916/7%EC%9D%987/
 */

export const CHILDCARE_MONTHS = 36;
export const CHILDCARE_HOURS_PER_DAY = 2;
export const CHILDCARE_HOURS_SHORT_DAY = 1;
/** 대상 나이 — 만 8세 이하 */
export const CHILDCARE_MAX_AGE = 8;

export interface ChildcareInput {
  /** 자녀 생년월일 YYYY-MM-DD */
  birthDate: string;
  /** 이미 사용한 개월 수 (0~36) */
  usedMonths: number;
  /** 월 평균 근무일 (기본 22일) */
  workDaysPerMonth?: number;
  /** 주당 근무시간 — 40 미만이면 시간선택제로 보고 하루 근무시간을 5일로 나눈다 */
  weeklyHours?: number;
  /** 기준일 (YYYY-MM-DD) — 테스트에서 고정하기 위해 */
  today?: string;
}

export type ChildcareStatus = "ok" | "not-eligible-age" | "used-up";

export interface ChildcareResult {
  status: ChildcareStatus;
  /** 대상 여부 안내에 쓸 만 나이 */
  age: number | null;
  /** 남은 사용 개월 (36 - 사용) */
  remainingMonths: number;
  /** 대상 나이까지 남은 개월 (자녀가 9세가 되기 전까지) */
  monthsUntilAgeLimit: number | null;
  /** 실제로 쓸 수 있는 개월 — 남은 36개월과 대상 나이 중 짧은 쪽 */
  usableMonths: number;
  workDaysPerMonth: number;
  /** 하루에 쓸 수 있는 시간 (2 또는 1) */
  hoursPerDay: number;
  /** 총 사용 가능 시간 */
  totalHours: number;
  /** 월 기준 사용 가능 시간 */
  hoursPerMonth: number;
  /** 사용이 끝나는 달 (YYYY-MM) */
  endsAt: string | null;
}

const DAY = 864e5;

function parseDate(value: string): Date | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const date = new Date(`${value}T00:00:00Z`);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** 만 나이 — 생일이 지났는지로 센다 */
export function ageAt(birth: Date, today: Date): number {
  let age = today.getUTCFullYear() - birth.getUTCFullYear();
  const beforeBirthday =
    today.getUTCMonth() < birth.getUTCMonth() ||
    (today.getUTCMonth() === birth.getUTCMonth() && today.getUTCDate() < birth.getUTCDate());
  if (beforeBirthday) age -= 1;
  return age;
}

/** 자녀가 만 (CHILDCARE_MAX_AGE+1)세가 되는 날까지 남은 개월 */
function monthsUntilAgeLimit(birth: Date, today: Date): number {
  const limit = new Date(birth);
  limit.setUTCFullYear(limit.getUTCFullYear() + CHILDCARE_MAX_AGE + 1);
  const months = Math.ceil((limit.getTime() - today.getTime()) / (DAY * 30.4375));
  return Math.max(0, months);
}

function addMonths(date: Date, months: number): string {
  const next = new Date(date);
  next.setUTCMonth(next.getUTCMonth() + months);
  return next.toISOString().slice(0, 7);
}

export function calcChildcare(input: ChildcareInput): ChildcareResult | null {
  const birth = parseDate(input.birthDate);
  const today = parseDate(input.today ?? new Date().toISOString().slice(0, 10));
  // 날짜가 없거나 미래면 계산하지 않는다 — 화면은 결과 카드 대신 안내를 보여 준다
  if (!birth || !today) return null;
  if (birth.getTime() > today.getTime()) return null;

  const age = ageAt(birth, today);
  const days = Number(input.workDaysPerMonth);
  const workDaysPerMonth = Number.isFinite(days) && days >= 1 && days <= 31 ? Math.floor(days) : 22;
  const weekly = Number(input.weeklyHours);
  // 1일 근무시간이 4시간 이하인 날은 1시간만 쓸 수 있다 — 주 5일 근무를 가정해 하루로 나눈다
  const dailyHours = Number.isFinite(weekly) && weekly > 0 ? Math.min(8, weekly / 5) : 8;
  const hoursPerDay = dailyHours <= 4 ? CHILDCARE_HOURS_SHORT_DAY : CHILDCARE_HOURS_PER_DAY;

  const used = Math.max(0, Math.min(CHILDCARE_MONTHS, Math.floor(Number(input.usedMonths) || 0)));
  const remainingMonths = Math.max(0, CHILDCARE_MONTHS - used);
  const monthsToLimit = age > CHILDCARE_MAX_AGE ? 0 : monthsUntilAgeLimit(birth, today);
  const usableMonths = Math.min(remainingMonths, monthsToLimit);

  const base: Omit<ChildcareResult, "status"> = {
    age,
    remainingMonths,
    monthsUntilAgeLimit: monthsToLimit,
    usableMonths,
    workDaysPerMonth,
    hoursPerDay,
    totalHours: usableMonths * workDaysPerMonth * hoursPerDay,
    hoursPerMonth: workDaysPerMonth * hoursPerDay,
    endsAt: usableMonths > 0 ? addMonths(today, usableMonths) : null,
  };

  if (age > CHILDCARE_MAX_AGE && monthsToLimit === 0) {
    return { status: "not-eligible-age", ...base };
  }
  if (usableMonths === 0) {
    return { status: "used-up", ...base };
  }
  return { status: "ok", ...base };
}

/** 근거 조문 — 화면 아래에 항상 붙는다 */
export const CHILDCARE_BASIS = {
  label: "「지방공무원 복무규정」 제7조의7⑧·별표 2 제5호(육아시간) — 2024. 7. 2. 개정",
  url: "https://govbrief.kr/scan/009916/7%EC%9D%987/",
  verifiedAt: "2026-11-30",
};

export const CHILDCARE_ASSUMPTIONS = [
  "자녀 1명당 총 36개월 범위에서 쓸 수 있어요(자녀가 2명이면 각각 따로, 같은 시간을 두 번 쓸 수는 없어요).",
  "대상은 만 8세 이하 또는 초등학교 2학년 이하 자녀예요.",
  "1일 근무시간이 4시간 이하인 날은 1일 1시간만 쓸 수 있어요.",
  "육아휴직·모성보호시간과 별개예요.",
];
