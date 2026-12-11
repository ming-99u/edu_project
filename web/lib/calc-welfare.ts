/**
 * 교직원 맞춤형복지 점수 계산 — 교육청별 배정 기준을 순수 함수로 옮긴 것.
 *
 * 왜 조심해야 하나
 *  맞춤형복지 점수(1점 = 1,000원)는 **교육청마다 산식이 다르다**. 전국 공통 법령으로 계산되는
 *  연가·육아시간과 달리, 기본·근속·가족 점수의 값은 교육청 조례·업무처리 지침이 정한다.
 *  그래서 이 파일은
 *   1) 지침 원문을 실제로 읽어 확인한 교육청(서울·경기)만 `verified: true` 로 두고,
 *   2) 확인하지 못한 교육청은 **국가 기준(인사혁신처 「공무원보수 등의 업무지침」 제11장)** 구조로
 *      참고값만 계산하며 `verified: false` 로 표시해 화면이 "확인 필요"를 함께 보여 주게 한다.
 *   3) 원문에 없는 값을 만들지 않는다 — 모르는 값은 null 이고 화면이 그 칸을 비운다.
 *
 * 확인한 원문 (2026-12-02)
 *  - 서울: 2026년도 공무원 맞춤형복지 업무처리 지침(시행용), 서울특별시교육청 노사협력담당관
 *          기본 1,100점 / 근속 0~10년 일괄 100점·11년차부터 10점씩(최대 350) / 배우자 200·직계존속 100·
 *          자녀 100·200·300 / 신규임용 50·5년차 이하 100 / 건강검진 200(격년)
 *  - 경기: 2026년 맞춤형복지제도 운영 안내(공무원·기간제교원·사립), 경기도교육청교직원복지센터
 *          기본 1,050점 / 근속 0~10년 일괄 100점·11년차부터 10점씩(최대 300) / 배우자 100·직계존속 50·
 *          자녀 50·100·200 / 저경력 1,000·800·600·400·200(1~5년차) / 건강검진 200(격년)
 *  - 국가 기준: 인사혁신처 「맞춤형 복지제도」 — 기본 400점 / 1년 근속당 10점(최고 300) /
 *          배우자 100·직계존비속 1인당 50·둘째 자녀 100·셋째부터 200
 *
 * 이 파일은 import 가 없다(tests/calc-welfare.test.cjs 가 그대로 실행한다).
 */

export type WelfareStaff = "official" | "teacher" | "staff" | "fixed";

export interface WelfareFamilyRule {
  /** 배우자 점수 */
  spouse: number;
  /** 직계존속 1인당 점수 */
  ascendant: number;
  /** 첫째 자녀 */
  child1: number;
  /** 둘째 자녀 */
  child2: number;
  /** 셋째 이상 자녀 1인당 */
  child3plus: number;
  /** 배우자를 포함해 가족 점수를 주는 부양가족 수 상한 (자녀는 이 상한에 걸리지 않는다) */
  maxDependents: number;
}

export interface WelfareSeniorityRule {
  /** 이 연차까지는 일괄 점수 */
  flatYears: number;
  /** 일괄 점수 */
  flat: number;
  /** flatYears 를 넘는 1년마다 더하는 점수 */
  perYearAfter: number;
  /** 상한 */
  max: number;
}

export interface WelfareOffice {
  /** 화면·주소에 쓰는 지역 이름 (lib/regions.ts 의 시도 표기와 같다) */
  code: string;
  /** 교육청 이름 */
  office: string;
  /** 기준 연도 */
  year: number;
  /** 기본복지점수 */
  base: number | null;
  seniority: WelfareSeniorityRule | null;
  family: WelfareFamilyRule | null;
  /** 추가 점수 — 확인된 것만 */
  extra: {
    /** 신규임용 축하 점수 */
    newHire?: number;
    /** 저경력자 점수 (n년차 → 점수) */
    lowCareer?: Record<number, number>;
    /** 건강검진 점수 (격년) */
    health?: number;
  };
  /** 운영 기간 */
  period?: string;
  /** 자율항목(복지점수) 청구 마감 */
  claimDeadline?: string;
  /** 근거 원문 */
  basis: { label: string; url: string };
  /** 지침 원문에서 값을 확인했는가 — false 면 국가 기준 구조의 참고값이다 */
  verified: boolean;
  /** 화면에 함께 보여 줄 한 줄 (직종·확인 사항) */
  note?: string;
}

/** 확인하지 못한 교육청에 쓰는 국가 기준 (인사혁신처 「공무원보수 등의 업무지침」 제11장) */
export const NATIONAL_RULE: Pick<WelfareOffice, "base" | "seniority" | "family"> = {
  base: 400,
  seniority: { flatYears: 0, flat: 0, perYearAfter: 10, max: 300 },
  family: { spouse: 100, ascendant: 50, child1: 50, child2: 100, child3plus: 200, maxDependents: 4 },
};

const NATIONAL_BASIS = {
  label: "인사혁신처 맞춤형 복지제도 (기본 400점·근속 10점/년·배우자 100점)",
  url: "https://www.mpm.go.kr/mpm/info/retireAnnuity/welfare/welfare01/",
};

const SEOUL_BASIS = {
  label: "서울특별시교육청 2026년도 공무원 맞춤형복지 업무처리 지침",
  url: "https://buseo.sen.go.kr/buseo/bu08/user/bbs/BD_selectBbsList.do?q_bbsSn=1233",
};

const GYEONGGI_BASIS = {
  label: "경기도교육청교직원복지센터 2026년 맞춤형복지제도 운영 안내",
  url: "https://gew.kr/gew/cm/cntnts/cntntsView.do?cntntsId=1604&mi=10786",
};

/**
 * 17개 시·도교육청 + 전국 기준 — lib/regions.ts 의 시도 표기와 같은 이름을 쓴다.
 * verified: false 인 교육청은 국가 기준 구조로 참고값만 계산한다(화면이 그 사실을 적는다).
 */
export const WELFARE_OFFICES: WelfareOffice[] = [
  {
    code: "서울",
    office: "서울특별시교육청",
    year: 2026,
    base: 1100,
    seniority: { flatYears: 10, flat: 100, perYearAfter: 10, max: 350 },
    family: { spouse: 200, ascendant: 100, child1: 100, child2: 200, child3plus: 300, maxDependents: 4 },
    extra: { newHire: 50, lowCareer: { 1: 100, 2: 100, 3: 100, 4: 100, 5: 100 }, health: 200 },
    period: "2026. 1. 1. ~ 12. 31.",
    claimDeadline: "2026. 12. 2.",
    basis: SEOUL_BASIS,
    verified: true,
    note: "공무원·기간제교원 지침 기준. 교육공무직원은 기본 800점·건강검진 200점으로 따로 안내됩니다.",
  },
  {
    code: "경기",
    office: "경기도교육청",
    year: 2026,
    base: 1050,
    seniority: { flatYears: 10, flat: 100, perYearAfter: 10, max: 300 },
    family: { spouse: 100, ascendant: 50, child1: 50, child2: 100, child3plus: 200, maxDependents: 4 },
    extra: { lowCareer: { 1: 1000, 2: 800, 3: 600, 4: 400, 5: 200 }, health: 200 },
    period: "2026. 1. 1. ~ 12. 31. (기간제교원은 2026. 3. 1. ~ 2027. 2. 28.)",
    claimDeadline: "2026. 12. 15.",
    basis: GYEONGGI_BASIS,
    verified: true,
    note: "공무원·기간제교원·사립학교 교직원 공통. 저경력 점수는 재직 중 1회만 받습니다.",
  },
  ...["인천", "부산", "대구", "광주", "대전", "울산", "세종", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주"].map(
    (code): WelfareOffice => ({
      code,
      office: `${code}교육청`,
      year: 2026,
      base: NATIONAL_RULE.base,
      seniority: NATIONAL_RULE.seniority,
      family: NATIONAL_RULE.family,
      extra: {},
      basis: NATIONAL_BASIS,
      verified: false,
      note: "교육청 지침의 배정 점수를 아직 확인하지 못해 국가 기준 구조로 계산한 참고값입니다. 포털의 내 배정 점수를 확인하세요.",
    }),
  ),
];

export function officeRule(code: string): WelfareOffice {
  return WELFARE_OFFICES.find((o) => o.code === code) ?? WELFARE_OFFICES[0];
}

// ── DB 기준값 덮어쓰기 (pipeline/sql/004_calc_rules.sql) ─────────────
//
// 파이프라인이 교육청 지침 글에서 뽑은 배정 점수는 DB(edu_calc_rules_public)로 들어오고,
// 이 파일의 기본값 위에 **뽑힌 칸만** 덮는다. 표가 없거나 값이 수상하면(범위 밖·형식 오류)
// 기본값을 그대로 쓴다 — 계산기가 조용히 틀린 숫자를 보여 주는 것보다 낫다.
// 이 함수는 import 없는 순수 함수다(tests/calc-welfare.test.cjs 가 그대로 실행한다).

export interface OfficeRuleOverride {
  /** 교육청 코드 (WELFARE_OFFICES 의 code) */
  code: string;
  /** DB payload — WelfareOffice 의 일부 칸만 있어도 된다 */
  payload: unknown;
  year?: number | null;
  verified?: boolean | null;
}

function numOr(value: unknown, min: number, max: number): number | null {
  const num = typeof value === "number" ? value : typeof value === "string" ? Number(value) : NaN;
  if (!Number.isFinite(num)) return null;
  const rounded = Math.round(num);
  return rounded >= min && rounded <= max ? rounded : null;
}

function textOr(value: unknown, max: number): string | null {
  if (typeof value !== "string") return null;
  const text = value.trim();
  return text && text.length <= max ? text : null;
}

function urlish(value: unknown): string | null {
  const text = textOr(value, 400);
  return text && /^https?:\/\//i.test(text) ? text : null;
}

function objectOf(value: unknown): Record<string, unknown> | null {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
}

/** 저경력 점수 — {1: 100, …} 또는 DB jsonb 의 문자열 키 {"1": 100} 둘 다 받는다 */
function lowCareerOf(value: unknown): Record<number, number> | null {
  const source = objectOf(value);
  if (!source) return null;
  const out: Record<number, number> = {};
  for (const [key, raw] of Object.entries(source)) {
    const year = Number(key);
    const points = numOr(raw, 1, 5000);
    if (Number.isInteger(year) && year >= 1 && year <= 5 && points !== null) out[year] = points;
  }
  return Object.keys(out).length ? out : null;
}

export function applyOfficeRule(base: WelfareOffice, override: OfficeRuleOverride): WelfareOffice {
  const payload = objectOf(override.payload);
  if (!payload) return base;

  const next: WelfareOffice = {
    ...base,
    seniority: base.seniority ? { ...base.seniority } : null,
    family: base.family ? { ...base.family } : null,
    extra: { ...base.extra, lowCareer: base.extra.lowCareer ? { ...base.extra.lowCareer } : undefined },
    basis: { ...base.basis },
  };

  const baseScore = numOr(payload.base, 100, 20000);
  if (baseScore !== null) next.base = baseScore;

  const seniority = objectOf(payload.seniority);
  if (seniority) {
    const rule: WelfareSeniorityRule = {
      flatYears: numOr(seniority.flatYears, 0, 40) ?? next.seniority?.flatYears ?? 0,
      flat: numOr(seniority.flat, 0, 2000) ?? next.seniority?.flat ?? 0,
      perYearAfter: numOr(seniority.perYearAfter, 1, 100) ?? next.seniority?.perYearAfter ?? 0,
      max: numOr(seniority.max, 0, 5000) ?? next.seniority?.max ?? 0,
    };
    if (rule.perYearAfter > 0) next.seniority = rule;
  }

  const family = objectOf(payload.family);
  if (family) {
    const rule: WelfareFamilyRule = {
      spouse: numOr(family.spouse, 0, 3000) ?? next.family?.spouse ?? 0,
      ascendant: numOr(family.ascendant, 0, 3000) ?? next.family?.ascendant ?? 0,
      child1: numOr(family.child1, 0, 3000) ?? next.family?.child1 ?? 0,
      child2: numOr(family.child2, 0, 3000) ?? next.family?.child2 ?? 0,
      child3plus: numOr(family.child3plus, 0, 3000) ?? next.family?.child3plus ?? 0,
      maxDependents: numOr(family.maxDependents, 0, 10) ?? next.family?.maxDependents ?? 4,
    };
    if (rule.spouse + rule.ascendant + rule.child1 > 0) next.family = rule;
  }

  const extra = objectOf(payload.extra);
  if (extra) {
    const newHire = numOr(extra.newHire, 1, 3000);
    if (newHire !== null) next.extra.newHire = newHire;
    const health = numOr(extra.health, 1, 3000);
    if (health !== null) next.extra.health = health;
    const lowCareer = lowCareerOf(extra.lowCareer);
    if (lowCareer) next.extra.lowCareer = lowCareer;
  }

  next.year = numOr(payload.year, 2000, 2100) ?? numOr(override.year, 2000, 2100) ?? base.year;

  const basis = objectOf(payload.basis);
  const basisUrl = urlish(basis?.url) ?? urlish(base.basis.url);
  const basisLabel = textOr(basis?.label, 200) ?? base.basis.label;
  next.basis = { label: basisLabel, url: basisUrl ?? base.basis.url };

  const period = textOr(payload.period, 80);
  if (period) next.period = period;
  const claimDeadline = textOr(payload.claimDeadline, 40);
  if (claimDeadline) next.claimDeadline = claimDeadline;

  // 지침 원문에서 뽑은 값이면 "확인 필요" 안내를 지운다 — 남의 안내가 그대로 남으면 화면이 거짓말을 한다
  const verified = payload.verified === true || override.verified === true;
  const note = payload.note === null ? null : textOr(payload.note, 300);
  if (note) next.note = note;
  else if (verified && !base.verified) next.note = undefined;
  if (verified) next.verified = true;

  return next;
}

/** 기본값 17개 교육청 위에 DB 값(있는 교육청만)을 덮는다 — 순서는 기본값 그대로 */
export function applyOfficeRules(defaults: WelfareOffice[], overrides: OfficeRuleOverride[]): WelfareOffice[] {
  const byCode = new Map<string, OfficeRuleOverride>();
  for (const override of overrides) {
    if (override && typeof override.code === "string" && override.code) byCode.set(override.code, override);
  }
  return defaults.map((office) => {
    const override = byCode.get(office.code);
    return override ? applyOfficeRule(office, override) : office;
  });
}

/** 근속 점수 — 확인된 산식 그대로 (연차가 음수·소수여도 표 밖의 값을 만들지 않는다) */
export function seniorityScore(rule: WelfareSeniorityRule | null, years: number): number {
  if (!rule) return 0;
  const y = Math.max(0, Math.floor(Number.isFinite(years) ? years : 0));
  if (y <= rule.flatYears) return rule.flat;
  return Math.min(rule.flat + (y - rule.flatYears) * rule.perYearAfter, rule.max);
}

/** 가족 점수 — 배우자·직계존속은 상한(4인) 안에서, 자녀는 인원수와 관계없이 모두 */
export function familyScore(rule: WelfareFamilyRule | null, input: { spouse: boolean; dependents: number; children: number }): number {
  if (!rule) return 0;
  const spouse = input.spouse ? 1 : 0;
  const dependents = Math.max(0, Math.min(Math.floor(input.dependents || 0), Math.max(0, rule.maxDependents - spouse)));
  const children = Math.max(0, Math.floor(input.children || 0));
  let total = (input.spouse ? rule.spouse : 0) + dependents * rule.ascendant;
  for (let i = 1; i <= children; i += 1) {
    total += i === 1 ? rule.child1 : i === 2 ? rule.child2 : rule.child3plus;
  }
  return total;
}

export interface WelfareInput {
  /** 교육청 코드 (WELFARE_OFFICES 의 code) */
  office: string;
  /** 정근수당 근무연수 기준 근속연수 */
  serviceYears: number;
  spouse: boolean;
  /** 배우자를 뺀 부양가족(직계존속 등) 수 */
  dependents: number;
  /** 자녀 수 (첫째·둘째·셋째 이상 점수가 다르다) */
  children: number;
  /** 올해 발령 월 (1~12). 작년 이전에 발령했으면 null */
  hireMonth: number | null;
  /** 기간제 교원·교육공무직 (계약 기간이 1년 미만이면 월할) */
  fixedTerm: boolean;
  /** 기간제 계약 개월 (1~12). 모르면 12 */
  contractMonths?: number;
  /** 올해 건강검진 배정 대상인가 (격년제) */
  healthCheckup?: boolean;
  /** 단체보험 의료비보장을 면제받아 자율항목으로 돌아오는 점수 (포털 가입내역에서 확인) */
  insuranceOptOutPoints?: number;
  /** 직종 — 저경력·신규 점수를 직종별로 다르게 주는 교육청이 있어 화면 표시에만 쓴다 */
  staff?: WelfareStaff;
}

export interface WelfareResult {
  office: WelfareOffice;
  /** 배정 기준 점수 (월할 전) */
  base: number;
  seniority: number;
  family: number;
  /** 신규임용·저경력·건강검진 등 추가 점수 */
  extra: number;
  extraItems: { label: string; points: number }[];
  /** 월할 계산에 쓰인 개월 수 (12면 월할 없음) */
  months: number;
  /** 월할 계산 후 총점 (기본·근속·가족에만 적용) */
  total: number;
  /** 1점 = 1,000원 환산 */
  won: number;
  /** 단체보험 면제로 더 쓸 수 있는 점수 */
  optOut: number;
  /** 월할이 적용된 항목과 아닌 항목 — 화면이 그대로 적는다 */
  prorated: string[];
  notProrated: string[];
}

/** 올해 근무 개월 — 발령 월이 있으면 그 달부터 12월까지(그 달 포함) */
export function monthsThisYear(hireMonth: number | null, contractMonths?: number): number {
  if (hireMonth === null || hireMonth === undefined) return 12;
  const month = Math.max(1, Math.min(12, Math.floor(hireMonth)));
  const byHire = 13 - month;
  if (typeof contractMonths === "number" && contractMonths > 0) {
    return Math.max(0, Math.min(byHire, Math.floor(contractMonths)));
  }
  return byHire;
}

/** 소수점 둘째 자리 미만 절사 — 지침의 "소수점 둘째자리 미만 절사"를 따른다 */
function floor2(value: number): number {
  return Math.floor(value * 100) / 100;
}

export function calcWelfare(input: WelfareInput, offices: WelfareOffice[] = WELFARE_OFFICES): WelfareResult {
  const office = offices.find((o) => o.code === input.office) ?? offices[0] ?? WELFARE_OFFICES[0];
  const base = office.base ?? 0;
  const seniority = seniorityScore(office.seniority, input.serviceYears);
  const family = familyScore(office.family, input);

  const extraItems: { label: string; points: number }[] = [];
  if (office.extra.newHire && input.hireMonth !== null && input.hireMonth !== undefined) {
    extraItems.push({ label: "신규임용 축하", points: office.extra.newHire });
  }
  if (office.extra.lowCareer && input.serviceYears <= 5) {
    const year = Math.max(1, Math.floor(input.serviceYears) || 1);
    const points = office.extra.lowCareer[year];
    if (points) extraItems.push({ label: `저경력 ${year}년차`, points });
  }
  if (office.extra.health && input.healthCheckup) {
    extraItems.push({ label: "건강검진(격년)", points: office.extra.health });
  }
  const extra = extraItems.reduce((sum, item) => sum + item.points, 0);

  const fixed = Boolean(input.fixedTerm);
  const months = fixed ? monthsThisYear(input.hireMonth ?? null, input.contractMonths) : monthsThisYear(input.hireMonth ?? null);
  const ratio = Math.max(0, Math.min(1, months / 12));
  const prorated = ["기본", "근속", "가족"];
  const notProrated = extraItems.map((item) => item.label);

  const total = floor2((base + seniority + family) * ratio) + extra;
  const optOut = Math.max(0, Number(input.insuranceOptOutPoints) || 0);

  return {
    office,
    base,
    seniority,
    family,
    extra,
    extraItems,
    months,
    total,
    won: Math.round(total * 1000),
    optOut,
    prorated,
    notProrated,
  };
}

/** 점수 → "1,234점 (123만 4,000원)" — 화면·테스트가 같은 표기를 쓴다 */
export function formatPoints(points: number): string {
  const rounded = Math.round(points * 100) / 100;
  const text = Number.isInteger(rounded) ? rounded.toLocaleString("ko-KR") : rounded.toLocaleString("ko-KR", { maximumFractionDigits: 2 });
  return `${text}점`;
}

export function formatWon(points: number): string {
  const won = Math.round(points * 1000);
  const man = Math.floor(won / 10000);
  const rest = won % 10000;
  if (man && rest) return `${man.toLocaleString("ko-KR")}만 ${rest.toLocaleString("ko-KR")}원`;
  if (man) return `${man.toLocaleString("ko-KR")}만원`;
  return `${won.toLocaleString("ko-KR")}원`;
}

/**
 * 자율항목 청구 마감이 이미 지난 날짜인가 — 계산기가 "마감 뒤에는 쓰지 못한 점수가 사라져요"만
 * 적어 두면, 12월 2일이 지난 뒤에도 아직 청구할 수 있는 것처럼 읽힌다(2026-12-11 점검).
 *
 * "2026. 12. 2." 처럼 연도가 있는 값만 판단하고(연도가 없으면 이번 해로 추정하지 않는다),
 * 날짜를 못 읽으면 `past: false` 다. `today` 는 테스트용(YYYY-MM-DD).
 */
export function claimDeadlineState(
  claimDeadline?: string | null,
  today?: string,
): { date: string | null; past: boolean } {
  const raw = String(claimDeadline ?? "").trim();
  const match = raw.match(/(20\d{2})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})/);
  if (!match) return { date: null, past: false };
  const iso = `${match[1]}-${match[2].padStart(2, "0")}-${match[3].padStart(2, "0")}`;
  const day = today ?? new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);
  return { date: iso, past: iso < day };
}
