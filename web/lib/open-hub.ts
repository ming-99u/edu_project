/**
 * "지금 볼 수 있는 교직원 자료" 모음(`/open`)의 묶음 계산 — DB 없이 도는 순수 함수.
 *
 * 홈은 검색·교육청·분야로 흩어져 있고 `/latest`는 이번 주 새 자료만 보여 준다. 검색으로 들어온 사람이
 * "지금 뭘 확인할 수 있지"를 한 화면에서 훑고 여러 글을 눌러 나가게 하는 페이지가 `/open` 이다.
 * 화면은 배포 때 한 번 그리므로(revalidate=false) 이 계산도 그때 한 번만 한다.
 *
 * 묶음 (네 사이트 공통 구조)
 *   - 마감임박 : D-7 이내 — 가장 먼저 보여 준다
 *   - 시·도교육청별 : 교육청 허브 링크와 건수
 *   - 분야별   : 분야 페이지 링크와 건수
 *   - 대상별   : 제목·대상 문구에서 교직원 대상 낱말(교사·신규·관리자…)로 묶는다
 */
import { daysUntil, deadlineEnd } from "./deadline";

export interface OpenHubItem {
  slug: string;
  name: string;
  category: string | null;
  region: string | null;
  district: string | null;
  /** 남은 날 — 상시(종료일 없음)는 null */
  days: number | null;
  /** 화면용 D-day 문구 */
  dday: string;
  summary: string | null;
}

export interface CountItem {
  name: string;
  count: number;
}

export interface OpenHub {
  total: number;
  /** D-7 이내(오늘 마감 포함) */
  closingSoon: OpenHubItem[];
  /** 마감임박순 전체(상시는 뒤) */
  all: OpenHubItem[];
  /** 오늘 마감 건수 */
  todayCount: number;
  /** 내일~D-7 — 오늘 마감을 뺀 숫자(묶음이 겹치지 않게) */
  withinWeek: number;
  /** D-8 이후 마감 */
  later: number;
  /** 원문에 상시·수시·연중으로 적힌 건수 */
  always: number;
  /** 날짜를 못 읽은 건수 — '기간 확인'(상시로 추정하지 않는다) */
  unknown: number;
  regions: CountItem[];
  categories: CountItem[];
  targets: CountItem[];
}

/** 대상 묶음 — 제목·지원대상 문구에 이 낱말이 있으면 그 묶음으로 센다 (한 글은 한 묶음에만) */
export const TARGET_BUCKETS: { name: string; words: string[] }[] = [
  { name: "교사", words: ["교사", "교원", "수업", "담임", "교과"] },
  { name: "신규·저경력", words: ["신규", "저경력", "임용", "초임"] },
  { name: "관리자(교장·교감)", words: ["교장", "교감", "관리자", "보직"] },
  { name: "교육공무직·기간제", words: ["공무직", "기간제", "대체", "계약직", "실무사"] },
  { name: "특수·보건·영양·사서", words: ["특수", "보건", "영양", "사서", "상담"] },
  { name: "전 직원", words: ["전 교직원", "전교직원", "모든 교직원", "전 직원", "교직원 전체"] },
];

export interface OpenHubRow {
  slug?: string | null;
  name: string;
  category?: string | null;
  region?: string | null;
  district?: string | null;
  deadline?: string | null;
  apply_end?: string | null;
  summary?: string | null;
  target?: string | null;
}

function ddayLabel(days: number | null, always: boolean): string {
  if (days === null) return always ? "상시" : "기간 확인";
  if (days === 0) return "오늘 마감";
  return `D-${days}`;
}

/** 원문 마감 문구가 상시·수시·연중인가 — 날짜를 못 읽은 글과 구분한다 */
export function isAlwaysOpen(row: OpenHubRow): boolean {
  return /상시|수시|연중/.test(`${row.deadline ?? ""} ${row.apply_end ?? ""}`.trim());
}

/** 제목·대상·요약에서 대상 묶음 하나를 고른다 (앞에 있는 묶음이 이긴다) */
export function targetBucketOf(row: OpenHubRow): string | null {
  const text = `${row.name} ${row.target ?? ""} ${row.summary ?? ""}`;
  for (const bucket of TARGET_BUCKETS) {
    if (bucket.words.some((word) => text.includes(word))) return bucket.name;
  }
  return null;
}

/** 여러 행 → 허브 묶음. 마감이 지난 자료는 여기 들어오기 전에 이미 빠져 있어야 한다(이중 방어) */
export function buildOpenHub(rows: OpenHubRow[], now: Date = new Date()): OpenHub {
  const items: OpenHubItem[] = [];
  const regionCount = new Map<string, number>();
  const categoryCount = new Map<string, number>();
  const targetCount = new Map<string, number>();
  let todayCount = 0;
  let withinWeek = 0;
  let later = 0;
  let always = 0;
  let unknown = 0;

  for (const row of rows) {
    const slug = row.slug;
    if (!slug) continue;
    const end = deadlineEnd(row.apply_end ?? null, row.deadline ?? null);
    const days = end ? daysUntil(end, now) : null;
    if (days !== null && days < 0) continue;
    if (days === null) {
      if (isAlwaysOpen(row)) always += 1;
      else unknown += 1;
    } else if (days === 0) todayCount += 1;
    else if (days <= 7) withinWeek += 1;
    else later += 1;

    items.push({
      slug,
      name: row.name,
      category: row.category ?? null,
      region: row.region ?? null,
      district: row.district ?? null,
      days,
      dday: ddayLabel(days, days === null && isAlwaysOpen(row)),
      summary: row.summary ?? null,
    });

    const region = (row.region ?? "").trim() || "전국";
    regionCount.set(region, (regionCount.get(region) ?? 0) + 1);
    if (row.category) categoryCount.set(row.category, (categoryCount.get(row.category) ?? 0) + 1);
    const bucket = targetBucketOf(row);
    if (bucket) targetCount.set(bucket, (targetCount.get(bucket) ?? 0) + 1);
  }

  const closingSoon = items.filter((item) => item.days !== null && item.days <= 7);
  const all = [...items].sort(
    (a, b) => (a.days ?? Number.POSITIVE_INFINITY) - (b.days ?? Number.POSITIVE_INFINITY) || a.name.localeCompare(b.name)
  );

  const sorted = (map: Map<string, number>): CountItem[] =>
    [...map.entries()]
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));

  return {
    total: items.length,
    closingSoon,
    all,
    todayCount,
    withinWeek,
    later,
    always,
    unknown,
    regions: sorted(regionCount),
    categories: sorted(categoryCount),
    targets: TARGET_BUCKETS.map((b) => ({ name: b.name, count: targetCount.get(b.name) ?? 0 })).filter(
      (t) => t.count > 0
    ),
  };
}
