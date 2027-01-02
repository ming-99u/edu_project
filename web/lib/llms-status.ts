/**
 * llms.txt 머리말에 넣는 수집 상태 한 줄 (2026-12-22).
 *
 * 왜: AI 에이전트가 "인천·전북 자료가 왜 없나"를 모른 채 "자료가 13곳에서 온다"고만 읽었다.
 * 전북 jbe_budget 은 12월 내내 접속이 끊겨(해외 IP 차단 의심) 새 글이 하나도 안 들어오는데
 * llms.txt 어디에도 그런 말이 없었다. 마지막 수집 날짜와 막힌 출처를 한 줄로 적어 둔다.
 *
 * 규칙
 *   - DB 의 edu_source_status 행(SourceStatusRow)만 본다 — 없는 값을 지어내지 않는다.
 *   - 날짜는 KST(한국시간) 기준 YYYY-MM-DD. 저장 시각은 UTC ISO 다.
 *   - rows 가 비어 있으면(표 없음·조회 실패) null — 줄 자체를 넣지 않는다.
 */
import { sourceLabel } from "./program-contact";

export interface LlmsStatusRow {
  source: string;
  /** ok | warn | blocked | failed */
  status: string;
  last_attempt?: string | null;
  last_success?: string | null;
  consecutive_failures?: number | null;
  note?: string | null;
}

const HEALTHY = new Set(["ok", "warn"]);

/** UTC ISO 시각 → KST 날짜(YYYY-MM-DD). 해석 못 하면 null */
export function kstDay(value?: string | null): string | null {
  if (!value) return null;
  const ms = Date.parse(value);
  if (!Number.isFinite(ms)) return null;
  return new Date(ms + 9 * 3600e3).toISOString().slice(0, 10);
}

export function collectionStatusLine(rows: LlmsStatusRow[]): string | null {
  const list = (rows ?? []).filter((row) => row && row.source);
  if (!list.length) return null;
  // 마지막 수집 날짜 — 모든 출처의 마지막 시도(없으면 마지막 성공) 중 가장 늦은 날
  const lastDay =
    list
      .map((row) => kstDay(row.last_attempt) ?? kstDay(row.last_success))
      .filter((day): day is string => Boolean(day))
      .sort()
      .pop() ?? null;
  const healthy = list.filter((row) => HEALTHY.has(String(row.status))).length;
  const limited = list.filter((row) => !HEALTHY.has(String(row.status)));
  const head = `수집 상태${lastDay ? `(${lastDay} KST 기준)` : ""}: 출처 ${list.length}곳 중 ${healthy}곳 정상 수집`;
  if (!limited.length) return `${head}.`;
  const details = limited.map((row) => {
    const days = Math.max(0, Math.floor(Number(row.consecutive_failures) || 0));
    const lastSuccess = kstDay(row.last_success);
    const state = [
      days > 0 ? `연속 ${days}일 실패` : String(row.status) === "blocked" ? "수집 차단" : "수집 실패",
      lastSuccess ? `마지막 성공 ${lastSuccess}` : "성공 기록 없음",
    ].join(", ");
    return `${sourceLabel(row.source) ?? row.source}(${row.source}) ${state}`;
  });
  return `${head} · 수집 제한: ${details.join(" · ")} — 이 출처의 새 자료는 아직 사이트에 없을 수 있습니다.`;
}

/** 홈·`/open` 에 보여 줄 짧은 수집 제한 안내 (2027-01-02).
 *
 * llms.txt 의 긴 상태 줄과 달리 화면에서는 한 줄로 알린다 — 인천 ice_labor 가 다시 막혔을 때
 * 방문자가 "인천 자료가 왜 없나"를 모른 채 헛걸음하지 않게. 막힌 출처가 없으면 null(줄을 넣지 않는다).
 */
export function limitedSourcesNotice(rows: LlmsStatusRow[]): string | null {
  const limited = (rows ?? []).filter((row) => row && row.source && !HEALTHY.has(String(row.status)));
  if (!limited.length) return null;
  const names = Array.from(new Set(limited.map((row) => sourceLabel(row.source) ?? row.source)));
  return `지금 ${names.join(" · ")} 자료는 수집이 잠시 막혀 새 글이 늦게 올라올 수 있어요.`;
}
