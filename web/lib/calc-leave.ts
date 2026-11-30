/**
 * 교직원 연가 일수 계산 — 「지방공무원 복무규정」 제7조(2024-07-02 개정) 표를 그대로 옮긴 순수 함수.
 *
 * 왜 이 계산기인가: 연가 표는 **전국 공통 법령**이라 교육청별 규칙표 없이도 정확히 답할 수 있다.
 * (맞춤형복지 포인트는 교육청마다 산식이 달라 "전국 공통 계산기"로 만들면 틀린 답을 자신 있게 보여 준다.)
 *
 * 지키는 것
 *  - 표에 없는 구간을 만들지 않는다. 재직 1개월 미만은 연가가 없다(null).
 *  - 교원은 「교원휴가에 관한 예규」를 따르므로 같은 값을 **참고값**으로만 보여 주고 그 사실을 화면에 적는다.
 *  - 연가보상비는 20일을 넘을 수 없다(같은 조 ④).
 *
 * 이 파일은 import 가 없다(tests/calc-leave.test.cjs 가 그대로 실행한다).
 * 근거: 지방공무원 복무규정 제7조 — https://govbrief.kr/scan/009916/7/
 */

export type StaffKind = "teacher" | "official" | "staff";

export interface LeaveInput {
  /** 재직기간 개월 수 (1년 = 12) */
  months: number;
  /** 구분 — 교원이면 참고값 안내를 붙인다 */
  kind: StaffKind;
  /** 경력직·특수경력직으로 5년 미만 + 조례가 정한 유사경력 (각 3일 가산) */
  similarCareer?: boolean;
  /** 시간선택제 주당 근무시간 (전일제면 0 또는 40) */
  weeklyHours?: number;
  /** 올해 사용한 연가 일수 */
  used?: number;
  /** 해당 연도 결근·정직·강등·직위해제가 없음 */
  noAbsence?: boolean;
  /** 병가가 없거나, 연가보상비를 받지 못한 잔여 연가가 있음 */
  noSickLeaveOrUnpaid?: boolean;
}

export interface LeaveResult {
  /** 올해 연가 일수 (가산 포함, 시간선택제 환산 전) */
  base: number;
  /** 표에서 나온 기본 일수 */
  table: number;
  /** 유사경력 가산 (0 또는 3) */
  similarBonus: number;
  /** 시간선택제 환산 계수 (1 이면 전일제) */
  ratio: number;
  /** 화면에 보여 줄 최종 연가 일수 (소수 첫째 자리) */
  entitlement: number;
  used: number;
  remaining: number;
  /** 연가보상비를 받을 수 있는 일수 — 20일 상한 */
  compensable: number;
  /** 다음 해 +1일 대상인지 (조 ③) */
  nextYearBonus: number;
  /** 교원 — 예규 확인 전이라 참고값 */
  referenceOnly: boolean;
}

/** 재직기간(개월) → 연가 일수. 표에 없는 값(1개월 미만)은 null */
export function leaveDaysForMonths(months: number): number | null {
  if (!Number.isFinite(months) || months < 1) return null;
  if (months < 12) return 11;
  if (months < 36) return 15;
  if (months < 48) return 16;
  if (months < 60) return 17;
  if (months < 72) return 20;
  return 21;
}

/** 연가보상비 상한 — 「지방공무원 복무규정」 제7조④ (20일 초과 불가) */
export const MAX_COMPENSATION_DAYS = 20;

const round1 = (n: number) => Math.round(n * 10) / 10;

/**
 * 연가 계산. 입력이 표 밖이면 null (화면은 결과 카드 대신 안내를 보여 준다).
 */
export function calcLeave(input: LeaveInput): LeaveResult | null {
  const months = Math.floor(Number(input.months));
  const table = leaveDaysForMonths(months);
  if (table === null) return null;

  const similarBonus = input.similarCareer && months < 60 ? 3 : 0;
  const base = table + similarBonus;

  const weekly = Number(input.weeklyHours);
  const ratio = Number.isFinite(weekly) && weekly > 0 && weekly < 40 ? weekly / 40 : 1;
  const entitlement = ratio === 1 ? base : round1(base * ratio);

  const usedRaw = Number(input.used);
  const used = Number.isFinite(usedRaw) && usedRaw > 0 ? Math.min(usedRaw, entitlement) : 0;
  const remaining = round1(Math.max(0, entitlement - used));
  const compensable = Math.min(remaining, MAX_COMPENSATION_DAYS);
  const nextYearBonus = input.noAbsence && input.noSickLeaveOrUnpaid ? 1 : 0;

  return {
    base,
    table,
    similarBonus,
    ratio,
    entitlement,
    used,
    remaining,
    compensable,
    nextYearBonus,
    referenceOnly: input.kind === "teacher",
  };
}

/** 근거 조문 — 화면 아래에 항상 붙는다 */
export const LEAVE_BASIS = {
  label: "「지방공무원 복무규정」 제7조(연가일수) — 2024. 7. 2. 개정",
  url: "https://govbrief.kr/scan/009916/7/",
  teachers: {
    label: "교원은 「교원휴가에 관한 예규」를 따릅니다 (방학 중 연가 처리도 다름)",
    url: "https://www.law.go.kr/LSW/lsRvsRsnListP.do?chrClsCd=010102&lsId=009916&lsRvsGubun=all",
  },
  verifiedAt: "2026-11-30",
};

/** 화면에 늘 붙는 가정 — 계산 결과를 과신하지 않게 */
export const LEAVE_ASSUMPTIONS = [
  "재직기간은 임용일부터 오늘까지의 개월 수로 계산했어요(호봉·승급과 다름).",
  "경력직·특수경력직 5년 미만의 유사경력 가산은 지자체 조례가 정한 경우에만 붙어요.",
  "시간선택제는 주당 근무시간 비례로 환산했어요(별표 2).",
  "연가보상비는 20일을 넘을 수 없고, 8시간 미만 잔여분은 보상 대신 이월·저축해요.",
];

/** 재직기간 개월 수 — 임용일(YYYY-MM-DD)부터 기준일까지. 잘못된 날짜면 null */
export function monthsBetween(start: string, today: string = new Date().toISOString().slice(0, 10)): number | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(start) || !/^\d{4}-\d{2}-\d{2}$/.test(today)) return null;
  const [sy, sm, sd] = start.split("-").map(Number);
  const [ty, tm, td] = today.split("-").map(Number);
  let months = (ty - sy) * 12 + (tm - sm);
  if (td < sd) months -= 1;
  return months < 0 ? null : months;
}
