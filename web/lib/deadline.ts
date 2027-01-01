/**
 * 마감일 계산 — 찜 목록 정렬과 마감 임박 알림(D-7, D-1)에 쓴다.
 * 서버(크론)와 브라우저 모두에서 쓰므로 외부 의존성 없이 작성한다.
 */
import { docKind } from "./doc-type";

const DATE_RE = /(\d{4})[-.](\d{1,2})[-.](\d{1,2})/g;

/**
 * 마감 날짜(YYYY-MM-DD). apply_end 가 있으면 그 값, 없으면 마감 문구의 마지막 날짜.
 *   "2026-11-02 ~ 2026-11-22" → "2026-11-22", "상시" → null
 */
export function deadlineEnd(applicationEnd?: string | null, deadlineText?: string | null): string | null {
  if (applicationEnd && /^\d{4}-\d{2}-\d{2}/.test(applicationEnd)) return applicationEnd.slice(0, 10);
  if (!deadlineText || deadlineText.includes("상시")) return null;
  const all = Array.from(deadlineText.matchAll(DATE_RE));
  const last = all[all.length - 1];
  if (!last) return null;
  return `${last[1]}-${last[2].padStart(2, "0")}-${last[3].padStart(2, "0")}`;
}

/** 오늘 날짜(한국 시간) — YYYY-MM-DD. 서버(UTC 러너 포함)와 브라우저가 같은 날을 보게 한다 */
export function kstToday(now: Date = new Date()): string {
  return new Date(now.getTime() + 9 * 3600e3).toISOString().slice(0, 10);
}

/**
 * UTC 시각(ISO 8601) → 한국 날짜(YYYY-MM-DD).
 *
 * 2026-12-07: DB 의 collected_at 은 UTC 로 쌓이는데 화면에서 앞 10자만 잘라 썼다. 06:40 KST(21:40 UTC 전날)
 * 수집분이 "정보 확인일 2026-12-06" 으로 하루 밀렸다. 날짜만 적힌 값·못 읽는 값은 앞 10자를 그대로 둔다.
 */
/**
 * 둘 중 늦은 시각 — 정보 확인일(dateModified)을 고를 때 쓴다.
 *
 * 2026-12-09: 상세의 '정보 확인일'이 collected_at 만 보고 있어, 본문이 그대로인 글을 다시 가공해도
 * (upsert 가 'unchanged' 로 빠져 collected_at 이 멈춤) 12-01 처럼 8일 전 날짜가 남았다.
 * 2차 가공 반영 시각(refined_at)까지 함께 보고 늦은 쪽을 쓴다.
 */
export function latestIso(...values: (string | null | undefined)[]): string | null {
  let best: string | null = null;
  let bestMs = -Infinity;
  for (const value of values) {
    if (!value) continue;
    const ms = Date.parse(value);
    // 날짜만 적힌 값(YYYY-MM-DD)은 UTC 자정으로 읽어도 순서가 뒤집히지 않는다
    const stamp = Number.isNaN(ms) ? -Infinity : ms;
    if (stamp > bestMs) {
      best = value;
      bestMs = stamp;
    }
  }
  return best;
}

export function kstDate(iso?: string | null): string | null {
  if (!iso) return null;
  const ms = Date.parse(iso);
  if (Number.isNaN(ms)) return /^\d{4}-\d{2}-\d{2}/.test(iso) ? iso.slice(0, 10) : null;
  return new Date(ms + 9 * 3600e3).toISOString().slice(0, 10);
}

/**
 * 신청이 끝난 자료인가 — 종료일(apply_end)이 있으면 그 값, 없으면 마감 문구의 마지막 날짜로 본다.
 * 날짜를 못 읽는 상시·기간 미상은 "끝나지 않았다"로 본다(화면에서 빼지 않는다).
 *
 * 2026-12-03: status='expired' 만 믿지 않고 목록·검색·추천·사이트맵이 **날짜로도 한 번 더** 거르는 기준이다.
 * (수집이 마감을 하루 늦게 반영해도 지난 공고가 목록에 새지 않게 — 이중 방어)
 */
export function isPastEnd(
  applicationEnd?: string | null,
  deadlineText?: string | null,
  now: Date = new Date(),
): boolean {
  const end = deadlineEnd(applicationEnd, deadlineText);
  return end !== null && daysUntil(end, now) < 0;
}

/** 행 단위 마감 판정에 필요한 최소 모양 — DB select 에 name·apply_end·deadline 만 있으면 된다 */
export interface DeadlineRow {
  /** 원문 제목 — 자료형(지침·운영계획·서식) 판정에 쓴다 */
  name?: string | null;
  /** 신청 종료일 (YYYY-MM-DD) */
  apply_end?: string | null;
  /** 마감일·마감 문구 — 자료형에서는 신청 마감이 아니라 '청구·신청 마감'이다 */
  deadline?: string | null;
  /** programs.guide — 있으면 guide.doc_type 을 제목보다 먼저 믿는다(원본 JSON 의 doc_type·파싱본의 docType) */
  guide?: unknown;
}

/** guide(원본 JSON 또는 파싱본)의 글 유형 — 없으면 null */
export function guideDocType(guide: unknown): string | null {
  if (!guide || typeof guide !== "object") return null;
  const raw = guide as Record<string, unknown>;
  const value = raw.doc_type ?? raw.docType;
  return typeof value === "string" ? value : null;
}

/**
 * 자료형(지침·운영계획·매뉴얼·서식) 글인가 — 공고형(notice)이 아니다.
 * 판정은 화면 공통 창구(lib/doc-type.ts docKind)를 쓴다 — 카드·상세·목록이 서로 다른 말을 하지 않게.
 */
export function isGuideRow(row: DeadlineRow): boolean {
  return docKind(row.name ?? null, guideDocType(row.guide)) !== "notice";
}

/**
 * 행 단위 '신청이 끝난 자료' 판정 — 목록·검색·추천·사이트맵·API·통계·llms 가 같은 기준을 쓴다.
 *
 * 2026-12-31: 자료형(지침·서식)의 deadline 은 신청 종료일이 아니라 지침에 적힌 **청구·신청 마감**이다
 * (예: "자율항목 복지점수 청구 마감: 2026. 12. 15."). 지났다고 폐기할 자료가 아니라 /open 의
 * '청구 마감 지난 자료' 로 보낼 자료다 — DB 만료 규칙(2026-12-30 PR #79)과 같은 기준이다.
 * 그래서 자료형은 deadline 을 보지 않고 신청 종료일(apply_end)만으로 지났는지 본다.
 * (공고형은 예전처럼 apply_end → 없으면 마감 문구의 마지막 날짜로 본다.)
 */
export function isPastEndFor(row: DeadlineRow, now: Date = new Date()): boolean {
  if (isGuideRow(row)) return isPastEnd(row.apply_end ?? null, null, now);
  return isPastEnd(row.apply_end ?? null, row.deadline ?? null, now);
}

/** 행의 '신청 종료일' — 자료형의 deadline(청구·신청 마감)은 신청 종료일로 세지 않는다 */
export function closingEndFor(row: DeadlineRow): string | null {
  return deadlineEnd(row.apply_end ?? null, isGuideRow(row) ? null : row.deadline ?? null);
}

/**
 * DB 조회용 "아직 볼 수 있는 자료" 조건 (PostgREST `.or()` 문자열).
 * 종료일이 비어 있는 자료(상시·기간 미상)는 남기고, 종료일이 오늘보다 앞선 자료만 뺀다.
 * 화면 단에서 isPastEnd 로 한 번 더 거르므로, 여기서는 넉넉히 남겨도 된다.
 */
export function openEndFilter(today: string = kstToday()): string {
  return `apply_end.is.null,apply_end.gte.${today}`;
}

/** 오늘(한국 시간) 기준 남은 날짜. 오늘 마감이면 0, 지났으면 음수 */
export function daysUntil(end: string, now: Date = new Date()): number {
  const today = kstToday(now);
  const a = Date.UTC(+today.slice(0, 4), +today.slice(5, 7) - 1, +today.slice(8, 10));
  const b = Date.UTC(+end.slice(0, 4), +end.slice(5, 7) - 1, +end.slice(8, 10));
  return Math.round((b - a) / 864e5);
}

/**
 * 마감 문구의 마지막 조각에 "까지"를 붙인다 — "2026-11-02 ~ 2026-11-22" → "11월 22일까지".
 * 원문이 이미 "까지"·"이내"로 끝나면 그대로 둔다. 예전에는 무조건 붙여서
 * "사업 공고일 ~ 예산 소진 시까지까지", "종료일 이후 12개월 이내까지"처럼 겹쳐 나왔다.
 */
export function untilSuffix(text: string): string {
  const raw = text.includes(" ~ ") ? (text.split(" ~ ").pop() ?? "").trim() : text.trim();
  return /(까지|이내)$/.test(raw) ? raw : `${raw}까지`;
}

/** 화면 표시용: D-3, 오늘 마감, 마감됨 */
export function dDayLabel(days: number | null): string {
  if (days === null) return "상시";
  if (days < 0) return "마감됨";
  if (days === 0) return "오늘 마감";
  return `D-${days}`;
}

/**
 * 화면용 신청 기간 — "2026-10-02 ~ 2026-11-20" 같은 원문 문자열을
 * "10월 2일 ~ 11월 20일" 로 바꾸고 남은 날(D-13)을 함께 준다.
 * 날짜를 못 읽으면 원문 문자열을 그대로 돌려준다 ("연초 공고" 같은 문장).
 */
export function deadlineDisplay(
  deadlineText?: string | null,
  applicationEnd?: string | null,
  now: Date = new Date()
): { text: string; days: number | null; dday: string; closed: boolean } {
  const end = deadlineEnd(applicationEnd, deadlineText);
  if (!end) {
    const raw = (deadlineText ?? "").trim();
    // 원문에 상시·수시·연중으로 적힌 글만 '상시'다. 날짜를 못 읽은 글을 '상시 신청 가능'으로 뭉개면
    // 5일 뒤 마감인 공고를 상시로 오해한다(2026-12-10 유아놀이상담사 글). 그런 글은 '기간 확인'으로 둔다.
    const always = /상시|수시|연중|매월|매달|매년|분기|반기|정기/.test(raw);
    // "상시 접수(매월 1~15일 신청)" 처럼 접수 주기가 함께 적혔으면 그 문장을 그대로 보여 준다 —
    // "상시 신청 가능"으로 줄이면 어떻게 신청하는지가 사라진다(2026-12-11).
    const text = always ? (raw.length > 12 ? raw : "상시 신청 가능") : raw || "기간 확인";
    return { text, days: null, dday: always ? "상시" : "기간 확인", closed: false };
  }
  const days = daysUntil(end, now);
  const dates = Array.from((deadlineText ?? "").matchAll(DATE_RE)).map((m) => `${+m[2]}월 ${+m[3]}일`);
  // 올해가 아닌 해에 끝나면 연도를 붙인다 — "2월 17일 ~ 2월 16일" 처럼 보이지 않게
  // '올해'는 서버(UTC 러너·캐시)와 브라우저가 같은 한국 날짜로 판정한다. now.getFullYear() 는 UTC 기준이라
  // 2027-01-01 07:00 KST(= 2026-12-31 22:00 UTC)에 서버는 "2027년"을 붙이고 클라이언트는 빼서
  // 하이드레이션 #418 이 났다(2027-01-01 /latest·/timeline·/category/contract).
  const endYear = +end.slice(0, 4);
  const todayYear = +kstToday(now).slice(0, 4);
  const endLabel = `${endYear !== todayYear ? `${endYear}년 ` : ""}${+end.slice(5, 7)}월 ${+end.slice(8, 10)}일`;
  const text = dates.length >= 2 ? `${dates[0]} ~ ${endLabel}` : `${endLabel}까지`;
  return { text, days, dday: dDayLabel(days), closed: days < 0 };
}
