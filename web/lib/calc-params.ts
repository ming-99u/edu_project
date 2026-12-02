/**
 * 계산기 주소 파라미터 — `/calculator/welfare?office=경기&years=12&children=2` 같은 링크를 읽고 쓴다.
 *
 * 왜 필요한가
 *  계산은 브라우저에서만 해서 입력값이 서버에 남지 않는다(개인정보다). 대신 링크로 값을 넘길 수 있으면
 *  학교에서 "이 링크 열어 봐" 하고 같은 조건을 함께 볼 수 있고, 블로그·게시판에서 계산 예시를 링크로
 *  공유할 수 있다. AI 답변도 계산기 주소를 인용할 때 파라미터를 붙일 수 있다.
 *
 * 지키는 것
 *  - 값은 화면이 받는 모양만 통과시킨다(숫자 범위·날짜 형식·교육청 코드). 이상한 값은 조용히 기본값.
 *  - 비밀 값이 아니다 — 주소에 남아도 되는 값(교육청·근속연수·자녀 수 등)만 다룬다.
 *  - 이 파일은 import 가 없다(tests/calc-params.test.cjs 가 그대로 실행한다).
 */

export interface ParamSource {
  get(key: string): string | null;
}

export function paramsFrom(search: string): ParamSource {
  return new URLSearchParams(search.startsWith("?") ? search.slice(1) : search);
}

function int(value: string | null, min: number, max: number): number | null {
  if (value === null || value.trim() === "") return null;
  if (!/^\d{1,4}$/.test(value.trim())) return null;
  const n = Number(value.trim());
  return n >= min && n <= max ? n : null;
}

function dec(value: string | null, min: number, max: number): number | null {
  if (value === null || value.trim() === "") return null;
  if (!/^\d{1,3}(\.\d{1,2})?$/.test(value.trim())) return null;
  const n = Number(value.trim());
  return n >= min && n <= max ? n : null;
}

function flag(value: string | null): boolean | null {
  if (value === null) return null;
  const v = value.trim().toLowerCase();
  if (["1", "true", "y", "yes", "on", "예"].includes(v)) return true;
  if (["0", "false", "n", "no", "off", "아니오"].includes(v)) return false;
  return null;
}

function date(value: string | null): string | null {
  if (!value) return null;
  const trimmed = value.trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) return null;
  const d = new Date(`${trimmed}T00:00:00Z`);
  // 2019-02-31 처럼 없는 날짜는 Date 가 3월로 넘겨 버린다 — 다시 문자열로 만들어 같은지 본다
  if (Number.isNaN(d.getTime()) || d.toISOString().slice(0, 10) !== trimmed) return null;
  return trimmed;
}

function pick<T extends string>(value: string | null, allowed: readonly T[]): T | null {
  if (!value) return null;
  const v = value.trim();
  return (allowed as readonly string[]).includes(v) ? (v as T) : null;
}

// ── 맞춤형복지 점수 계산기 ─────────────────────────────────────
export interface WelfarePrefill {
  office?: string;
  years?: number;
  spouse?: boolean;
  dependents?: number;
  children?: number;
  /** null = 올해 이전 발령 */
  hireMonth?: number | null;
  fixedTerm?: boolean;
  contractMonths?: number;
  healthCheckup?: boolean;
  optOut?: number;
}

export function parseWelfareParams(source: ParamSource, officeCodes: readonly string[]): WelfarePrefill {
  const out: WelfarePrefill = {};
  const office = pick(source.get("office"), officeCodes);
  if (office) out.office = office;
  const years = int(source.get("years"), 0, 60);
  if (years !== null) out.years = years;
  const spouse = flag(source.get("spouse"));
  if (spouse !== null) out.spouse = spouse;
  const dependents = int(source.get("dependents"), 0, 10);
  if (dependents !== null) out.dependents = dependents;
  const children = int(source.get("children"), 0, 10);
  if (children !== null) out.children = children;
  const hire = source.get("hire") ?? source.get("hireMonth");
  if (hire !== null) {
    if (hire.trim() === "before") out.hireMonth = null;
    else {
      const month = int(hire, 1, 12);
      if (month !== null) out.hireMonth = month;
    }
  }
  const fixed = flag(source.get("fixed"));
  if (fixed !== null) out.fixedTerm = fixed;
  const months = int(source.get("months"), 1, 12);
  if (months !== null) out.contractMonths = months;
  const health = flag(source.get("health"));
  if (health !== null) out.healthCheckup = health;
  const optOut = int(source.get("optout"), 0, 9999);
  if (optOut !== null) out.optOut = optOut;
  return out;
}

export interface WelfareState extends Required<Omit<WelfarePrefill, "hireMonth">> {
  hireMonth: number | null;
}

export function buildWelfareQuery(state: WelfareState): string {
  const params = new URLSearchParams();
  if (state.office && state.office !== "서울") params.set("office", state.office);
  if (state.years) params.set("years", String(state.years));
  if (state.spouse) params.set("spouse", "1");
  if (state.dependents) params.set("dependents", String(state.dependents));
  if (state.children) params.set("children", String(state.children));
  if (state.hireMonth) params.set("hire", String(state.hireMonth));
  if (state.fixedTerm) {
    params.set("fixed", "1");
    if (state.contractMonths) params.set("months", String(state.contractMonths));
  }
  if (state.healthCheckup) params.set("health", "1");
  if (state.optOut) params.set("optout", String(state.optOut));
  return params.toString();
}

// ── 연가 일수 계산기 ──────────────────────────────────────────
export type LeaveKind = "teacher" | "official" | "staff";
export const LEAVE_KINDS: readonly LeaveKind[] = ["teacher", "official", "staff"];

export interface LeavePrefill {
  kind?: LeaveKind;
  hiredAt?: string;
  used?: number;
  weekly?: number;
  similar?: boolean;
  noAbsence?: boolean;
  noSick?: boolean;
}

export function parseLeaveParams(source: ParamSource): LeavePrefill {
  const out: LeavePrefill = {};
  const kind = pick(source.get("kind"), LEAVE_KINDS);
  if (kind) out.kind = kind;
  const hiredAt = date(source.get("hired") ?? source.get("hiredAt"));
  if (hiredAt) out.hiredAt = hiredAt;
  const used = dec(source.get("used"), 0, 99);
  if (used !== null) out.used = used;
  const weekly = int(source.get("weekly"), 1, 40);
  if (weekly !== null) out.weekly = weekly;
  const similar = flag(source.get("similar"));
  if (similar !== null) out.similar = similar;
  const noAbsence = flag(source.get("noabsence"));
  if (noAbsence !== null) out.noAbsence = noAbsence;
  const noSick = flag(source.get("nosick"));
  if (noSick !== null) out.noSick = noSick;
  return out;
}

export interface LeaveState {
  kind: LeaveKind;
  hiredAt: string;
  used: number;
  weekly: number;
  similar: boolean;
  noAbsence: boolean;
  noSick: boolean;
}

export function buildLeaveQuery(state: LeaveState): string {
  const params = new URLSearchParams();
  if (state.kind !== "official") params.set("kind", state.kind);
  if (state.hiredAt) params.set("hired", state.hiredAt);
  if (state.used) params.set("used", String(state.used));
  if (state.weekly) params.set("weekly", String(state.weekly));
  if (state.similar) params.set("similar", "1");
  if (state.noAbsence) params.set("noabsence", "1");
  if (state.noSick) params.set("nosick", "1");
  return params.toString();
}

// ── 육아시간 계산기 ───────────────────────────────────────────
export interface ChildcarePrefill {
  birthDate?: string;
  usedMonths?: number;
  workDays?: number;
  mode?: "full" | "part";
  weekly?: number;
}

export function parseChildcareParams(source: ParamSource): ChildcarePrefill {
  const out: ChildcarePrefill = {};
  const birth = date(source.get("birth") ?? source.get("birthDate"));
  if (birth) out.birthDate = birth;
  const used = int(source.get("used"), 0, 36);
  if (used !== null) out.usedMonths = used;
  const days = int(source.get("days"), 1, 31);
  if (days !== null) out.workDays = days;
  const mode = pick(source.get("mode"), ["full", "part"] as const);
  if (mode) out.mode = mode;
  const weekly = int(source.get("weekly"), 1, 40);
  if (weekly !== null) out.weekly = weekly;
  return out;
}

export interface ChildcareState {
  birthDate: string;
  usedMonths: number;
  workDays: number;
  mode: "full" | "part";
  weekly: number;
}

export function buildChildcareQuery(state: ChildcareState): string {
  const params = new URLSearchParams();
  if (state.birthDate) params.set("birth", state.birthDate);
  if (state.usedMonths) params.set("used", String(state.usedMonths));
  if (state.workDays && state.workDays !== 22) params.set("days", String(state.workDays));
  if (state.mode === "part") {
    params.set("mode", "part");
    if (state.weekly) params.set("weekly", String(state.weekly));
  }
  return params.toString();
}
