/**
 * `/open?cat=` 값 풀이 — 영문 슬러그(`contract`) 또는 분야명(`기간제·공무직`)을 분야 페이지로 바꾼다.
 *
 * 2026-12-29 점검: `/open?cat=contract` 가 `/open` 과 바이트까지 같은 HTML 이었다 — 주소 조건을 읽지 않았다.
 * 모르는 값·빈 값은 null(전체 보기)로 둔다.
 */
export function categoryFromQuery(cat: string | null | undefined): CategoryPage | null {
  const value = (cat ?? "").trim();
  if (!value) return null;
  return (
    categoryPageBySlug(value) ??
    categoryPageByCategory(value) ??
    CATEGORY_PAGES.find((page) => page.label === value) ??
    null
  );
}

/** 분야 필터 — cat 이 없거나 모르는 분야면 전체를 그대로 돌려준다 */
export function filterRowsByCategory<T extends OpenHubRow>(
  rows: T[],
  cat: string | null | undefined,
): { rows: T[]; page: CategoryPage | null } {
  const page = categoryFromQuery(cat);
  if (!page) return { rows, page: null };
  return { rows: rows.filter((row) => row.category === page.category), page };
}

/**
 * "지금 볼 수 있는 교직원 자료" 모음(`/open`)의 묶음 계산 — DB 없이 도는 순수 함수.
 *
 * 홈은 검색·교육청·분야로 흩어져 있고 `/latest`는 이번 주 새 자료만 보여 준다. 검색으로 들어온 사람이
 * "지금 뭘 확인할 수 있지"를 한 화면에서 훑고 여러 글을 눌러 나가게 하는 페이지가 `/open` 이다.
 * 화면은 배포 때 한 번 그리므로(revalidate=false) 이 계산도 그때 한 번만 한다.
 *
 * 묶음 (네 사이트 공통 구조)
 *   - 마감임박 : D-7 이내 — 가장 먼저 보여 준다
 *   - 기간 없음 : 상시·정기 접수(상시) / 지침·매뉴얼(지침·자료) / 원문 확인 필요(기간 확인)로 나눈다
 *     (2026-12-12: 지침 34건이 '기간 확인'에 몰려 "아직 신청 가능"으로 읽혔다)
 *   - 시·도교육청별 : 교육청 허브 링크와 건수
 *   - 분야별   : 분야 페이지 링크와 건수
 *   - 대상별   : 제목·대상 문구에서 교직원 대상 낱말(교사·신규·관리자…)로 묶는다
 */
import { daysUntil, deadlineEnd } from "./deadline";
import { docKind } from "./doc-type";
import { CATEGORY_PAGES, categoryPageByCategory, categoryPageBySlug, tidyTitle, type CategoryPage } from "./site";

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
  /** 원문에 상시·수시·연중(정기 접수 포함)으로 적힌 건수 */
  always: number;
  /** 날짜를 못 읽은 건수 — '기간 확인'(상시로 추정하지 않는다) */
  unknown: number;
  /** 신청 기간이 없는 지침·매뉴얼·운영계획(자료형) — '기간 확인'과 섞이지 않게 따로 센다 */
  material: number;
  /** 자료형 중 기간이 비어 있는 것 — 화면의 '지침·자료' 묶음 */
  materialItems: OpenHubItem[];
  /** 지침에 적힌 청구 마감이 이미 지난 자료 — '기간 확인'과 섞이지 않게 따로 센다 */
  pastClaim: OpenHubItem[];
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

function ddayLabel(days: number | null, always: boolean, pastClaim = false, material = false): string {
  if (days === null) {
    if (pastClaim) return "마감 지남";
    // 지침·매뉴얼은 신청 기간이 있는 공고가 아니다 — '기간 확인'이라면 "아직 신청할 수 있다"로 읽힌다
    if (material) return "지침·자료";
    return always ? "상시" : "기간 확인";
  }
  if (days === 0) return "오늘 마감";
  return `D-${days}`;
}

/**
 * 자료형(지침·운영계획·매뉴얼·서식)인가 — 신청 기간이 없는 게 정상인 글.
 *
 * 2026-12-12 점검: /open 의 '기간 확인 34건' 실체가 대부분 지침·매뉴얼·운영계획이었다.
 * 기간을 못 읽은 공고('기간 확인': 원문을 확인해야 함)와 성격이 반대라 따로 보여 준다.
 * 판정은 화면 공통 창구(lib/doc-type.ts)를 쓴다 — 카드·상세가 서로 다른 말을 하지 않게.
 */
export function isMaterialDoc(row: OpenHubRow): boolean {
  return docKind(row.name) !== "notice";
}

/**
 * 원문 마감 문구가 상시·수시·연중인가 — 날짜를 못 읽은 글과 구분한다.
 *
 * 2026-12-11: '상시·수시·연중' 세 낱말만 보던 것이, 매월 정기 접수(전북 공무원 주택임차비
 * "상시 접수·매월 1~15일 신청")를 '기간 확인'으로 밀어내 /open 상시가 0건이 됐다.
 * 매월·매달·매년·분기·반기·정기처럼 **반복되는 접수 주기**도 상시로 센다.
 */
export function isAlwaysOpen(row: OpenHubRow): boolean {
  const text = `${row.deadline ?? ""} ${row.apply_end ?? ""}`.trim();
  // 마감 칸이 딱 '상시' 인 글
  if (/^(?:상시|수시|연중)$/.test(text)) return true;
  // '상시 접수'·'수시 채용'처럼 행동 낱말이 붙은 것만 — '상시근로자' 같은 조건 문구를 상시로 읽지 않는다
  if (/(?:상시|수시|연중|정기)\s*(?:접수|신청|모집|공고|지원|운영|채용)|연중\s*수시|매월|매달|매년|분기|반기/.test(text)) {
    return true;
  }
  // 마감 칸이 비어 있어도 요약에 "매월 1~15일 신청"처럼 적힌 글이 있다(전북 주택임차비).
  // 낱말 하나로 판단하지 않고 **신청·접수 동작까지 붙은 문구**만 상시로 본다 — "매월 25일 지급"은 상시가 아니다.
  if (!text) return ALWAYS_IN_SUMMARY.test(row.summary ?? "");
  return false;
}

/** 요약에서 읽는 상시·정기 **접수** 문구 — 마감 칸이 비어 있는 글에만 쓴다 */
const ALWAYS_IN_SUMMARY =
  /(?:상시|수시|연중)\s*(?:접수|신청|모집|채용)|(?:매월|매달|매년|분기|반기|정기)\s*(?:\d{1,2}\s*(?:[~∼\-–～〜]\s*\d{1,2}\s*)?일\s*)?(?:까지\s*)?(?:신청|접수)/;

/**
 * 지침에 적힌 '청구 마감' 날짜 — 이미 지난 청구는 '기간 확인'이 아니라 '마감 지남'으로 보여 준다.
 *
 * 2026-12-11: 서울 맞춤형복지 지침(자율항목 청구·영수증 승인 마감 2026. 12. 2.)이 /open 의
 * '기간 확인' 칸에 남아, 교직원이 아직 청구할 수 있는 것처럼 보였다.
 * 해설 요약에 적힌 문장에서 **'청구·신청·제출 마감' 낱말 바로 뒤**의 연도 있는 날짜만 읽는다 —
 * 본문의 다른 날짜(적용기간·지급일)를 마감으로 오해하지 않게.
 */
export function claimDeadlineOf(row: OpenHubRow): string | null {
  const text = `${row.deadline ?? ""} ${row.summary ?? ""}`;
  const match = text.match(
    /(?:청구|신청|제출)\s*(?:[·ㆍ][가-힣\s]{2,12})?마감[^0-9]{0,15}(20\d{2})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})/,
  );
  if (match) {
    const [, year, month, day] = match;
    return `${year}-${month.padStart(2, "0")}-${day.padStart(2, "0")}`;
  }
  // 2026-12-31: 자료형(지침·운영계획)의 deadline 칸은 '청구·신청 마감' 날짜 그 자체다 —
  //   해설 요약에 '청구 마감' 낱말이 없어도(또는 날짜만 deadline 으로 옮겨져도) 그 날짜를 청구 마감으로 읽는다.
  //   예: cbe_welfare:1569968·jje_hr:1465147(2026-12-15) · sen_welfare:20260324135215163(2026-12-02).
  //   공고형(notice)의 deadline 은 신청 마감이라 여기서 읽지 않는다(예전처럼 문장의 '청구·신청 마감' 문구만).
  if (isMaterialDoc(row)) {
    return deadlineEnd(null, row.deadline ?? null);
  }
  return null;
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
  let material = 0;
  const materialItems: OpenHubItem[] = [];
  const pastClaim: OpenHubItem[] = [];

  for (const row of rows) {
    const slug = row.slug;
    if (!slug) continue;
    const materialDoc = isMaterialDoc(row);
    // 2026-12-31: 자료형(지침·운영계획·매뉴얼)의 deadline 은 신청 종료일이 아니라 '청구·신청 마감'이다.
    //   공고형처럼 D-day 로 세지 않고 신청 종료일(apply_end)만 날짜로 본다 — 상태·목록 필터(isPastEndFor)와 같은 기준.
    const end = deadlineEnd(row.apply_end ?? null, materialDoc ? null : row.deadline ?? null);
    const days = end ? daysUntil(end, now) : null;
    if (days !== null && days < 0) continue;
    // 지침의 청구 마감이 지난 자료 — 상시·기간 확인과 섞지 않고 따로 묶는다.
    // 2026-12-31: 자료형의 deadline 날짜는 위에서 days 로 세지 않으므로(신청 종료일이 없다) 여기서 claimDeadlineOf 가 받는다.
    const claim = days === null ? claimDeadlineOf(row) : null;
    const claimPast = claim !== null && daysUntil(claim, now) < 0;
    // 지침·매뉴얼·운영계획은 신청 기간이 없는 게 정상 — '기간 확인'과 섞이지 않는다(2026-12-12)
    if (claimPast) {
      // '청구 마감 지남' 묶음으로만 간다 — 오늘·7일 안·그 뒤 어느 묶음에도 세지 않는다
    } else if (days === null) {
      if (materialDoc) material += 1;
      else if (isAlwaysOpen(row)) always += 1;
      else unknown += 1;
    } else if (days === 0) todayCount += 1;
    else if (days <= 7) withinWeek += 1;
    else later += 1;

    const item: OpenHubItem = {
      slug,
      name: tidyTitle(row.name),
      category: row.category ?? null,
      region: row.region ?? null,
      district: row.district ?? null,
      days,
      dday: claimPast ? "마감 지남" : ddayLabel(days, days === null && isAlwaysOpen(row), false, materialDoc && days === null),
      summary: row.summary ?? null,
    };
    if (claimPast) pastClaim.push(item);
    else items.push(item);
    if (materialDoc && !claimPast) materialItems.push(item);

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
    // 전체 건수는 지난 청구 자료까지 센다 — 화면의 묶음(오늘·7일 안·그 뒤·상시·지침·자료·기간 확인·청구 마감 지남)의 합과 맞춘다
    total: items.length + pastClaim.length,
    closingSoon,
    all,
    todayCount,
    withinWeek,
    later,
    always,
    unknown,
    material,
    materialItems,
    pastClaim,
    regions: sorted(regionCount),
    categories: sorted(categoryCount),
    targets: TARGET_BUCKETS.map((b) => ({ name: b.name, count: targetCount.get(b.name) ?? 0 })).filter(
      (t) => t.count > 0
    ),
  };
}
