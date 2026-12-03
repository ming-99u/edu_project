/**
 * "비슷한 공고" 추천 — 상세 페이지 하단과 마감된 글 안내에서 쓰는 **점수 규칙 한 곳**.
 *
 * 복지모아·비즈모아·교원모아·공공임대모아가 같은 규칙을 쓰도록 DB 와 무관한 순수 함수로 둔다
 * (사이트마다 lib/recommend.ts 한 파일이 같은 내용이다 — 한쪽을 고치면 나머지도 같이 고친다).
 *
 * 점수 (2026-12-03 사용자 승인 기준)
 *   ① 같은 지역(시·도/시군구) +3 — 전국 공통 공고는 +1
 *   ② 같은 분야(카테고리) +2
 *   ③ 제목·요약·태그의 핵심 키워드가 겹칠 때마다 +2
 *   ④ 7일 안에 마감 +1
 *   동점이면 마감 임박 → 인기(조회수) → 최신 순으로 줄 세운다.
 *
 * 후보는 **지금 신청 가능한 것만** — 마감이 지난 글(status='expired' 이거나 신청 종료일이 지난 글)은 넣지 않는다.
 * 3건이 모자라면 마감 임박·인기 순으로 채워 빈칸이 생기지 않게 한다(rankRecommendations 의 limit 처리).
 *
 * 화면(서버·브라우저)과 테스트가 같이 쓰므로 외부 의존성 없이, lib/deadline.ts 만 쓴다.
 */
import { daysUntil, deadlineEnd } from "./deadline";

/** 점수 가중치 — 화면·테스트·문서가 같은 숫자를 본다 */
export const RECOMMEND_WEIGHTS = {
  /** 같은 시·도 / 시군구 */
  region: 3,
  /** 전국 공통 공고 */
  nationwide: 1,
  /** 같은 분야(카테고리) */
  category: 2,
  /** 핵심 키워드 하나가 겹칠 때마다 */
  keyword: 2,
  /** 7일 안 마감 */
  closingSoon: 1,
} as const;

/** 추천에 최소한 보여 줄 건수 — 모자라면 다른 공고로 채운다 */
export const RECOMMEND_MIN = 3;

/** 마감 임박으로 세는 날 수 */
export const CLOSING_SOON_DAYS = 7;

export interface RecommendSeed {
  category?: string | null;
  /** 시·도 (예: "서울") */
  region?: string | null;
  /** 시군구 (예: "관악구") */
  district?: string | null;
  /** 제목·요약·태그에서 뽑은 핵심 키워드 — lib/recommend.keywordsOf 로 만든다 */
  keywords?: string[];
  /** 이미 보여 준 글(현재 글·같은 지역 목록) — 후보에서 뺀다 */
  excludeSlugs?: string[];
}

export interface RecommendCandidate {
  slug?: string | null;
  category?: string | null;
  region?: string | null;
  district?: string | null;
  /** 신청 종료일(YYYY-MM-DD) */
  applicationEnd?: string | null;
  /** 마감 문구 — 종료일이 비어 있을 때 날짜를 읽는다 */
  deadlineText?: string | null;
  /** 원문 조회수 — 없는 출처는 null */
  views?: number | null;
  /** 최신순 동점 처리용 */
  createdAt?: string | null;
  /** 키워드 비교에 쓰는 제목·요약·태그 */
  name?: string | null;
  summary?: string | null;
  tags?: string[] | null;
}

/** 키워드로 세지 않는 흔한 낱말 */
const STOPWORDS = new Set([
  "지원", "지원사업", "사업", "신청", "공고", "안내", "모집", "대상", "기간", "방법",
  "경우", "관련", "운영", "실시", "제공", "확인", "문의", "접수", "선정", "결과",
  "안내문", "붙임", "첨부", "자료", "내용", "신청서", "제출", "대해", "위한", "따라",
]);

/**
 * 제목·요약·태그에서 핵심 키워드 — 2글자 이상, 숫자만 있는 토큰과 흔한 낱말은 뺀다.
 * 같은 낱말은 한 번만, 앞에서부터 최대 `max` 개.
 */
export function keywordsOf(...texts: (string | null | undefined | string[])[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const text of texts) {
    const parts = Array.isArray(text) ? text : [text ?? ""];
    for (const part of parts) {
      for (const raw of String(part ?? "").split(/[^0-9A-Za-z가-힣]+/)) {
        const word = raw.trim().toLowerCase();
        // 숫자로 시작하는 토큰(2026년·1인…)은 해마다·건마다 바뀌어 키워드로 쓰기 어렵다
        if (word.length < 2 || /^\d/.test(word) || STOPWORDS.has(word)) continue;
        if (seen.has(word)) continue;
        seen.add(word);
        out.push(word);
      }
    }
  }
  return out;
}

/** 전국 공통(지역 없음·"전국")인가 */
export function isNationwide(region?: string | null): boolean {
  const r = (region ?? "").trim();
  return !r || r === "전국";
}

/** 신청 종료일 — 없으면 null(상시·기간 미상) */
export function candidateEnd(c: RecommendCandidate): string | null {
  return deadlineEnd(c.applicationEnd ?? null, c.deadlineText ?? null);
}

/** 마감이 지났는가 — 종료일을 못 읽으면(상시) 지나지 않은 것으로 본다 */
export function isCandidateClosed(c: RecommendCandidate, now: Date = new Date()): boolean {
  const end = candidateEnd(c);
  return end !== null && daysUntil(end, now) < 0;
}

/**
 * 한 후보의 점수. 규칙은 위 주석의 ①~④ 그대로다.
 *  - 지역: 후보가 전국이면 +1, 시·도가 같으면 +3 (시군구까지 같아도 +3 — 시·도 일치에 준해 센다)
 *  - 분야: 양쪽 분야가 있고 같으면 +2
 *  - 키워드: 겹치는 키워드마다 +2 (후보 키워드는 이름·요약·태그에서 뽑는다)
 *  - 마감 임박: 7일 이내(오늘 포함) +1
 */
export function recommendScore(
  seed: RecommendSeed,
  candidate: RecommendCandidate,
  now: Date = new Date(),
): number {
  let score = 0;

  const seedRegion = (seed.region ?? "").trim();
  const candRegion = (candidate.region ?? "").trim();
  if (isNationwide(candRegion)) {
    score += RECOMMEND_WEIGHTS.nationwide;
  } else if (seedRegion && seedRegion !== "전국" && seedRegion === candRegion) {
    score += RECOMMEND_WEIGHTS.region;
  }

  if (seed.category && candidate.category && seed.category === candidate.category) {
    score += RECOMMEND_WEIGHTS.category;
  }

  const seedKeywords = new Set(seed.keywords ?? []);
  if (seedKeywords.size) {
    const candKeywords = new Set(keywordsOf(candidate.name, candidate.summary, candidate.tags ?? []));
    for (const word of seedKeywords) {
      if (candKeywords.has(word)) score += RECOMMEND_WEIGHTS.keyword;
    }
  }

  const end = candidateEnd(candidate);
  if (end) {
    const days = daysUntil(end, now);
    if (days >= 0 && days <= CLOSING_SOON_DAYS) score += RECOMMEND_WEIGHTS.closingSoon;
  }
  return score;
}

/**
 * 후보를 점수로 줄 세워 `limit` 건 — 마감된 글과 이미 보여 준 글은 먼저 뺀다.
 * 동점: 마감 임박 → 인기(조회수) → 최신. 상시(종료일 없음)는 마감 있는 글 뒤로 간다.
 */
export function rankRecommendations<T extends RecommendCandidate>(
  candidates: T[],
  seed: RecommendSeed,
  limit = RECOMMEND_MIN,
  now: Date = new Date(),
): T[] {
  const exclude = new Set((seed.excludeSlugs ?? []).filter(Boolean) as string[]);
  const scored = candidates
    .filter((c) => !!c.slug && !exclude.has(c.slug as string))
    .filter((c) => !isCandidateClosed(c, now))
    .map((candidate) => ({ candidate, score: recommendScore(seed, candidate, now) }));

  scored.sort((a, b) => {
    if (b.score !== a.score) return b.score - a.score;
    const da = daysLeft(a.candidate, now);
    const db = daysLeft(b.candidate, now);
    if (da !== db) return da - db; // 마감 임박 먼저, 상시(Infinity)는 뒤
    const va = a.candidate.views ?? 0;
    const vb = b.candidate.views ?? 0;
    if (vb !== va) return vb - va;
    return (b.candidate.createdAt ?? "").localeCompare(a.candidate.createdAt ?? "");
  });

  return scored.slice(0, Math.max(0, limit)).map((s) => s.candidate);
}

/** 남은 날 — 종료일이 없으면 Infinity(상시) */
function daysLeft(c: RecommendCandidate, now: Date): number {
  const end = candidateEnd(c);
  return end ? daysUntil(end, now) : Number.POSITIVE_INFINITY;
}
