/**
 * Supabase 데이터 접근 계층
 *
 * DB는 영문 컬럼을 쓰고, 테이블은 전부 `edu_` 접두사다(edu_programs / edu_blog_posts / edu_members …) —
 * 복지모아·비즈모아와 같은 Supabase 프로젝트를 쓰기 때문이다(pipeline/sql/001_edu_schema.sql).
 * UI 컴포넌트는 아직 Airtable 시절의 한글 키({ id, fields: { 사업명 ... } })를 기대합니다.
 * 그 간극을 이 파일의 매퍼가 흡수합니다. UI를 영문 키로 정리하면 매퍼만 걷어내면 됩니다.
 */
import { db, publicDb, sanitizeSearchTerm, PUBLIC_REVALIDATE } from "./supabase";
import { countReviewsByProgram } from "./community";
import { countFieldTips } from "./reviews";
import { DETAIL_STATUS, VISIBLE_STATUS } from "./program-status";
import { audienceByKey, CATEGORIES } from "./constants";
import { normalizeSido, sidoAliases } from "./regions";
import { daysUntil, deadlineEnd, isPastEnd, kstDate, kstToday, openEndFilter } from "./deadline";
import { rankRecommendations, RECOMMEND_MIN, type RecommendSeed } from "./recommend";
import { saneAmountText } from "./program-guide";
import { tidyTitle } from "./site";
import { activeSourceStatus } from "./program-contact";

// 어떤 상태를 보여 주는지는 lib/program-status.ts 가 정한다. 마감 정리가 내린 글(status='expired')은
// VISIBLE_STATUS 에 없으므로 목록·검색·추천·비교·사이트맵에서 자동으로 빠진다.
export { EXPIRED_STATUS, VISIBLE_STATUS, isExpired } from "./program-status";

// ── DB 로우 타입 ────────────────────────────────────────────

export interface ProgramRow {
  id: string;
  name: string;
  category: string | null;
  target: string | null;
  amount: string | null;
  apply_method: string | null;
  deadline: string | null;
  url: string | null;
  content_html: string | null;
  /** 상세 해설 (lib/program-guide.ts 로 걸러서 쓴다) */
  guide?: unknown;
  status: string | null;
  region: string | null;
  district: string | null;
  slug: string | null;
  created_at?: string;
  // MCP(gov-data) 2차 가공 필드 — 옛 데이터에는 없음
  summary?: string | null;
  source?: string | null;
  /** 출처 게시판의 글 번호 — JobPosting.identifier (2026-12-17) */
  source_id?: string | null;
  provider_name?: string | null;
  managing_agency?: string | null;
  contact?: string | null;
  /** 지원 유형 — "현금지급 / 년", "프로그램/서비스(서비스) / 년", "시설ㆍ공간ㆍ보육" 등 출처 표기 */
  benefit_type?: string | null;
  collected_at?: string | null;
  source_updated_at?: string | null;
  /** 2차 가공 반영 시각 — 정보 확인일(dateModified)은 collected_at 과 이 값 중 늦은 쪽 */
  refined_at?: string | null;
  // 신청 기간 — DB 컬럼명은 apply_start·apply_end 다(001_edu_schema.sql).
  // UI·컴포넌트가 쓰는 카멜 표기는 레코드 타입(ProgramRecord·BookmarkedProgram.applicationEnd)에서 유지한다.
  apply_start?: string | null;
  apply_end?: string | null;
  /** 출처 포털 등록일 (YYYY-MM-DD 문자열) */
  registered_at?: string | null;
  /** 한 줄 요약 제목 — guide.headline 을 PostgREST JSON 경로로 꺼낸 값(목록 select) */
  headline?: string | null;
  /** 마감 정리가 글을 내린 시각 (migration 023, status='expired' 일 때만 값이 있다) */
  deleted_at?: string | null;
  // 상세 페이지 인터랙티브 칸 (migration 022) — 컬럼이 없는 DB 에서는 그냥 undefined 다
  /** 함정·탈락 사유 TOP 3 [{title, detail}] */
  pitfalls?: unknown;
  /** 전년 대비 바뀐 기준 [{item, before, after, note?}] */
  year_changes?: unknown;
  /** 자가진단 문항 (예/아니오) */
  self_check_items?: unknown;
  /** 서류 준비 체크리스트 */
  checklist_docs?: unknown;
  // 자격 요건(elig_*) — 2차 가공이 원문에서 뽑은 값. 자가진단 문항 fallback 에 쓴다
  elig_age_min?: number | null;
  elig_age_max?: number | null;
  elig_income_max?: number | null;
  elig_household_min?: number | null;
  elig_household_max?: number | null;
  elig_regions?: string[] | null;
  elig_requires?: string[] | null;
}

export interface BlogPostRow {
  id: string;
  title: string | null;
  slug: string | null;
  content_html: string | null;
  meta_description: string | null;
  category: string | null;
  amount: string | null;
  target: string | null;
  url: string | null;
  status: string | null;
  blogger_url: string | null;
  program_id: string | null;
  published_at: string | null;
}

// ── UI 어댑터 (영문 로우 → 한글 fields) ──────────────────────

export interface ProgramRecord {
  id: string;
  fields: {
    사업명: string;
    카테고리: string;
    지원대상: string;
    지원금액: string;
    요약?: string;
    신청방법?: string;
    마감일?: string;
    공식URL?: string;
    슬러그?: string;
    시도?: string;
    시군구?: string;
    본문HTML?: string;
    발행상태?: string;
  };
  /** 공개된 회원 실무 팁 수 — 목록 카드의 `실무 팁 N` 배지 (0 이면 배지를 숨긴다) */
  reviewCount?: number;
  /** 한 줄 요약 제목(guide.headline) — 목록·검색 API 가 카드 제목 대신 읽을 수 있게 함께 싣는다 (2026-12-29) */
  headline?: string;
}

/**
 * 카드 배지용 후기 수 — 회원 실무 팁(lib/community.ts) + 현장 팁(lib/reviews.ts)을 id 별로 더한 값.
 *
 * 서버 렌더(`withReviewCounts`)와 브라우저 실시간 조회(`/api/community/counts`)가 **같은 규칙**을 쓰도록
 * 한곳에 모은다. 둘이 다른 규칙으로 세면 화면이 열리자마자 배지 숫자가 튄다.
 *
 * opts.revalidate — 서버 렌더는 PUBLIC_REVALIDATE(배포 전까지), 실시간 조회는 0(캐시 없음).
 * 집계가 실패해도 예외를 던지지 않는다(그 id 는 0).
 */
export async function countCardReviews(
  programIds: string[],
  opts: { revalidate?: number } = {},
): Promise<Record<string, number>> {
  const ids = Array.from(new Set(programIds.filter(Boolean))).slice(0, 100);
  if (!ids.length) return {};
  const [member, field] = await Promise.all([
    countReviewsByProgram(ids, opts).catch(() => ({} as Record<string, number>)),
    countFieldTips(ids, opts).catch(() => ({} as Record<string, number>)),
  ]);
  const counts: Record<string, number> = {};
  for (const id of ids) counts[id] = (member[id] ?? 0) + (field[id] ?? 0);
  return counts;
}

/**
 * 카드 목록에 팁 수를 붙인다 — 회원 실무 팁 + 현장 팁을 id 를 모아 **한 번씩** 센다(countCardReviews).
 * 집계가 실패해도 목록은 그대로 돌려준다 (배지만 빠지고 화면은 뜬다).
 *
 * 화면은 배포 때 만들어지므로(revalidate = false) 여기 후기 수는 그 뒤로 낡는다. 카드 배지는
 * components/ReviewBadge.tsx 가 /api/community/counts 로 숫자만 다시 받아 덮는다.
 */
async function withReviewCounts<T extends { id: string }>(records: T[]): Promise<T[]> {
  if (!records.length) return records;
  const counts = await countCardReviews(records.map((r) => r.id), { revalidate: PUBLIC_REVALIDATE });
  return records.map((r) => ({ ...r, reviewCount: counts[r.id] ?? 0 }));
}

export function toProgramRecord(row: ProgramRow): ProgramRecord {
  const headline = (row.headline ?? "").trim();
  return {
    id: row.id,
    ...(headline ? { headline } : {}),
    fields: {
      사업명: tidyTitle(row.name ?? ""),
      카테고리: row.category ?? "",
      지원대상: row.target ?? "",
      지원금액: saneAmountText(row.amount ?? ""),
      요약: row.summary ?? undefined,
      신청방법: row.apply_method ?? undefined,
      마감일: row.deadline ?? undefined,
      공식URL: row.url ?? undefined,
      슬러그: row.slug ?? undefined,
      시도: row.region ?? undefined,
      시군구: row.district ?? undefined,
      본문HTML: row.content_html ?? undefined,
      발행상태: row.status ?? undefined,
    },
  };
}

/**
 * 검색 대상 필드.
 * 사업명·지원대상만 보면 "서울", "창업" 같은 자연스러운 검색어가 걸리지 않는다.
 * 지역·카테고리·신청방법까지 넓혀 체감 적중률을 올린다.
 *
 * 2026-12-15 점검: "연가" 검색이 0건인데 관련 지침은 사이트에 있었다 — 제목·요약·대상에 '연가'가 없고
 * **본문**에만 있어서다("휴가"는 8건). 본문 칸(body_text)을 검색 대상에 넣는다.
 * (hashtags 는 text[] 라 ilike 가 되지 않는다. body_text 는 where 조건에만 쓰고 select 하지 않으므로
 *  전송량(egress)은 그대로다 — 005 로 칸이 생긴 뒤의 DB 가 전제다.)
 */
// summary: 카드에 보이는 한 줄 요약 — 흔히 부르는 이름이 여기 있다 ("구직급여(실업급여)")
const SEARCH_FIELDS = [
  "name",
  "summary",
  "target",
  "category",
  "region",
  "district",
  "apply_method",
  "body_text",
];

/** 검색어를 낱말로 분해. 너무 많으면 쿼리가 길어지므로 4개까지만 쓴다. */
function searchTerms(raw: string | null | undefined): string[] {
  if (!raw) return [];
  return raw
    .split(/\s+/)
    .map((t) => sanitizeSearchTerm(t))
    .filter((t) => t.length > 0)
    .slice(0, 4);
}

const PROGRAM_LIST_COLUMNS =
  "id,name,category,target,amount,summary,apply_method,deadline,apply_end,url,slug,region,district,status";
// 목록 API(/api/programs) 응답에는 한 줄 요약(headline)을 함께 싣는다(2026-12-29) — guide 전체를
// 싣지 않고 JSON 경로로 꺼낸다. PostgREST 문법(`칸->>키`) — 비즈모아 web/lib/programs.ts 와 같다.
const PROGRAM_LIST_COLUMNS_WITH_HEADLINE = `${PROGRAM_LIST_COLUMNS},headline:guide->>headline`;

/**
 * 목록 정렬 키 — 화면(정렬 선택)·API·DB 가 같은 세 가지만 본다.
 *   deadline : 마감임박순(기본) — D-day 가 가까운 순, 같은 날이면 최신순, 상시·기간미상은 맨 뒤
 *   latest   : 최신순
 *   views    : 인기순(조회수 edu_programs.views)
 * 옛 주소의 `sort=name` 은 받아만 주고(이름순) 화면 선택지에는 두지 않는다.
 */
export type ProgramSort = "deadline" | "latest" | "views" | "name";

export function normalizeSort(sort?: string | null): ProgramSort {
  if (sort === "latest" || sort === "views" || sort === "name") return sort;
  return "deadline";
}

/** views 컬럼이 없는 DB를 한 번만 확인한다 — 인기순 정렬만 실패하면 마감임박순으로 물러난다 */
let _viewsColumnMissing = false;

// ── programs 조회 ───────────────────────────────────────────

export interface ListProgramsParams {
  includeCommon?: boolean;
  cat?: string | null;
  q?: string | null;
  region?: string | null;
  sigungu?: string | null;
  sort?: string | null;
  pageSize?: number;
  /** 대상 필터 키 — 교원 / 기간제교원 / 교육공무직 / 행정직 (lib/constants.ts AUDIENCES) */
  audience?: string | null;
  /** 시작 행 인덱스(문자열). 응답의 offset을 그대로 되돌려주면 됩니다. */
  offset?: string | null;
}

/** Airtable 응답과 동일한 { records, offset } 형태를 유지합니다. */
export async function listPrograms(
  params: ListProgramsParams
): Promise<{ records: ProgramRecord[]; offset?: string }> {
  const pageSize = Math.min(params.pageSize ?? 30, 100);
  const from = Math.max(parseInt(params.offset || "0", 10) || 0, 0);

  // 공통 조건 — 분야·검색어. (검색: 공백으로 나눈 낱말을 모두 만족(AND), 낱말 하나는 아래 필드 중 어디에 있어도 됨(OR).
  //   "서울 청년" → (서울이 어딘가에) AND (청년이 어딘가에). supabase-js 의 .or() 를 여러 번 부르면 서로 AND 로 묶인다.)
  const requestedSort = normalizeSort(params.sort);
  const sort: ProgramSort = requestedSort === "views" && _viewsColumnMissing ? "deadline" : requestedSort;
  const today = kstToday();
  // 공통 조건에는 **아직 볼 수 있는 자료** 조건이 늘 붙는다 (status='expired' + 종료일 이중 방어).
  const base = () => {
    let q = publicDb()
      .from("edu_programs")
      .select(PROGRAM_LIST_COLUMNS_WITH_HEADLINE)
      .in("status", VISIBLE_STATUS)
      .or(openEndFilter(today));
    if (params.cat) q = q.eq("category", params.cat);
    // 대상 필터 — 제목·대상(target)에 그 대상의 말이 있는 자료만. 낱말끼리는 OR 이다.
    const audience = audienceByKey(params.audience);
    if (audience) {
      const terms = audience.terms.slice(0, 4);
      q = q.or(terms.flatMap((t) => [`name.ilike.%${t}%`, `target.ilike.%${t}%`]).join(","));
    }
    for (const term of searchTerms(params.q)) {
      q = q.or(SEARCH_FIELDS.map((f) => `${f}.ilike.%${term}%`).join(","));
    }
    return q;
  };
  // 정렬 — 기본은 마감임박순. 마감 없는(상시) 건은 뒤로 보낸다.
  // 2026-12-20: 같은 apply_end·created_at 인 행이 있어도 페이지 경계에서 순서가 흔들리지 않게
  // 마지막 키로 id 를 붙인다 — goegn_help:1413769 가 offset 30·60 경계에 중복으로 겹쳤다.
  const ordered = <Q extends { order: (c: string, o: { ascending: boolean; nullsFirst?: boolean }) => Q }>(q: Q, key: ProgramSort): Q => {
    if (key === "name") return q.order("name", { ascending: true }).order("id", { ascending: true });
    if (key === "latest") return q.order("created_at", { ascending: false }).order("id", { ascending: true });
    if (key === "views") {
      return q
        .order("views", { ascending: false, nullsFirst: false })
        .order("created_at", { ascending: false })
        .order("id", { ascending: true });
    }
    return q
      .order("apply_end", { ascending: true, nullsFirst: false })
      .order("created_at", { ascending: false })
      .order("id", { ascending: true });
  };

  // 한 번의 조회 — 정렬 키를 바꿔 다시 부를 수 있게 함수로 둔다(views 컬럼 없는 DB 대비)
  const fetchRows = async (key: ProgramSort): Promise<ProgramRow[]> => {
    if (params.includeCommon && params.region) {
      // 지역을 고른 목적은 "우리 교육청 것부터" — 지역 전용을 먼저, 전국 공통을 그 뒤에 이어 붙인다.
      const localOf = <Q extends { in: (c: string, v: string[]) => Q }>(q: Q): Q =>
        q.in("region", sidoAliases(params.region!));
      // 지역 전용 건수 — 전국 공통 쿼리의 시작 위치(offset)를 맞추는 데 쓴다 (같은 분야·검색·볼 수 있는 조건)
      let countQ = publicDb().from("edu_programs").select("id", { count: "exact", head: true }).in("status", VISIBLE_STATUS).or(openEndFilter(today));
      if (params.cat) countQ = countQ.eq("category", params.cat);
      for (const term of searchTerms(params.q)) countQ = countQ.or(SEARCH_FIELDS.map((f) => `${f}.ilike.%${term}%`).join(","));
      const { count, error: countError } = await localOf(countQ);
      if (countError) throw new Error(`programs 건수 조회 실패: ${countError.message}`);
      const localTotal = count ?? 0;

      const want = pageSize + 1; // 다음 페이지 존재 여부용 1건 더
      const local: ProgramRow[] = from < localTotal
        ? (((await ordered(localOf(base()), key).range(from, from + want - 1)).data ?? []) as unknown as ProgramRow[])
        : [];
      const remaining = want - local.length;
      let common: ProgramRow[] = [];
      if (remaining > 0) {
        const cFrom = Math.max(0, from - localTotal);
        const { data, error } = await ordered(base().eq("region", "전국"), key).range(cFrom, cFrom + remaining - 1);
        if (error) throw new Error(`programs 조회 실패: ${error.message}`);
        common = (data ?? []) as unknown as ProgramRow[];
      }
      return [...local, ...common];
    }
    let query = base();
    if (params.region) query = query.in("region", sidoAliases(params.region));
    // 다음 페이지 존재 여부를 알려면 한 건 더 받는다 — range 는 끝점을 포함한다
    const want = pageSize + 1;
    const { data, error } = await ordered(query, key).range(from, from + want - 1);
    if (error) throw new Error(`programs 조회 실패: ${error.message}`);
    return (data ?? []) as unknown as ProgramRow[];
  };

  let rows: ProgramRow[];
  try {
    rows = await fetchRows(sort);
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    if (sort === "views" && /views/i.test(message)) {
      _viewsColumnMissing = true;
      rows = await fetchRows("deadline");
    } else {
      throw err;
    }
  }

  // 이중 방어 — 응답 단에서 한 번 더: status 만으로는 못 거른 지난 공고를 뺀다.
  rows = rows.filter((r) => !isPastEnd(r.apply_end, r.deadline));

  const hasNext = rows.length > pageSize;
  const page = hasNext ? rows.slice(0, pageSize) : rows;

  return {
    records: await withReviewCounts(page.map(toProgramRecord)),
    ...(hasNext ? { offset: String(from + pageSize) } : {}),
  };
}

// 상세 조회 칸 — edu_programs 의 칸 전부에서 첨부 전문(attachment_text)만 뺀 것(001_edu_schema.sql).
// `*` 로 읽으면 화면이 쓰지 않는 전문(글당 최대 수십만 자)이 상세 페이지마다 딸려 온다.
// 테이블에 칸을 더하고 상세에서 쓰려면 여기에도 더한다.
const PROGRAM_DETAIL_COLUMNS =
  "id,slug,source,source_id,name,url,category,subcategory,region,district,provider_name,managing_agency,contact," +
  "target,amount,benefit_type,summary,apply_method,apply_start,apply_end,deadline,status,views,author,posted_at," +
  "hashtags,attachments,attachment_meta,attachment_hash,attachment_summary,content_hash,content_html,guide," +
  "documents,pitfalls,year_changes,self_check_items,checklist_docs,elig_age_min,elig_age_max,elig_income_max," +
  "elig_household_min,elig_household_max,elig_regions,elig_requires,elig_excludes,elig_needs_check,elig_confidence," +
  "elig_basis,collected_at,source_updated_at,registered_at,updated_at,refined_at,created_at,deleted_at";

export async function findProgramBySlug(
  slug: string,
  statuses: string[] = VISIBLE_STATUS
): Promise<ProgramRow | null> {
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select(PROGRAM_DETAIL_COLUMNS)
    .eq("slug", slug)
    .in("status", statuses)
    .limit(1)
    .maybeSingle();
  if (error) throw new Error(`programs 조회 실패: ${error.message}`);
  return (data as unknown as ProgramRow | null) ?? null;
}

/**
 * 상세 페이지용 — 마감으로 내려간 글(status='expired')도 함께 읽는다.
 * 내려간 글은 목록·검색에서 빠지지만 주소는 남아, 이 함수로 읽어 "마감된 지원사업" 안내를 보여 준다.
 * 행 자체가 지워진 뒤(유예 30일 경과)는 null → 404.
 */
export async function findProgramForDetail(slug: string): Promise<ProgramRow | null> {
  return findProgramBySlug(slug, DETAIL_STATUS);
}

// ── 지역 허브·새 소식 허브 (5분 캐시 publicDb) ───────────────────

const HUB_COLUMNS = `${PROGRAM_LIST_COLUMNS},apply_end,apply_start,registered_at,created_at`;
type HubRow = ProgramRow & { apply_end?: string | null; created_at?: string | null };

/** 마감이 가까운 순 — 날짜가 있는 사업 먼저, 상시·날짜 없음은 뒤로 */
function byDeadline(rows: HubRow[]): HubRow[] {
  const end = (r: HubRow) => deadlineEnd(r.apply_end, r.deadline) ?? "9999-12-31";
  return [...rows].sort((a, b) => end(a).localeCompare(end(b)));
}


/**
 * 같은 지역의 다른 자료 — 시군구가 있으면 그 시군구(및 시도 전체), 없으면 시도. 마감 가까운 순, 마감 지난 것 제외.
 * 전국 자료는 호출하지 않는다 (의미 없음).
 *
 * 2026-12-12 (전송량 절감) — 예전에는 `.neq("slug", 지금 자료)` 로 글마다 다른 SQL 을 던졌다.
 * 공개 읽기는 Next Data Cache 에 다음 배포까지 담기는데(lib/supabase.ts PUBLIC_REVALIDATE),
 * **SQL 문자열이 다르면 다른 항목**이라 상세 55쪽이 배포마다 제 교육청 80행을 각각 다시 받았다.
 * 지금 자료 빼기는 아래에서 하므로 쿼리에서는 빼고, 같은 교육청 상세가 한 번 읽은 결과를 나눠 쓴다.
 */
export async function listSameRegionPrograms(
  region: string,
  district: string | null | undefined,
  excludeSlug: string,
  limit = 4
): Promise<ProgramRecord[]> {
  const sido = normalizeSido(region);
  if (!sido || sido === "전국") return [];
  // 마감 가까운 순으로 80건만 읽고 그 안에서 고른다 — 예전에는 정렬 없이 500건을 받아
  // 상세 페이지를 그릴 때마다 500행을 JSON 으로 풀고 정렬했다(Workers CPU 10ms 에 부담).
  // 한 시도에 공개 글이 80건을 넘는 경우는 드물고, 넘어도 마감 가까운 80건에서 고르는 편이 낫다.
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select(HUB_COLUMNS)
    .in("region", sidoAliases(sido))
    .in("status", VISIBLE_STATUS)
    .or(openEndFilter())
    .order("apply_end", { ascending: true, nullsFirst: false })
    .limit(80);
  if (error) return [];
  const rows = (data ?? []) as unknown as HubRow[];
  const open = byDeadline(rows).filter(
    (r) => r.slug !== excludeSlug && !isPastEnd(r.apply_end, r.deadline)
  );
  return withReviewCounts(open.slice(0, limit).map(toProgramRecord));
}

/**
 * 상세 하단 폴백 — 같은 분야·같은 지역 사업이 모자랄 때 마감 임박 순으로 채운다.
 * (분야가 적은 초기에는 '이런 지원사업도 있어요' 가 아예 비어 한 페이지만 보고 나가게 된다)
 */
export async function listFallbackPrograms(excludeSlugs: string[], limit = 4): Promise<ProgramRecord[]> {
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select(HUB_COLUMNS)
    .in("status", VISIBLE_STATUS)
    .or(openEndFilter())
    .order("apply_end", { ascending: true, nullsFirst: false })
    .order("created_at", { ascending: false })
    .limit(limit + excludeSlugs.length);
  if (error) throw new Error(`programs 폴백 조회 실패: ${error.message}`);
  const skip = new Set(excludeSlugs);
  return withReviewCounts(
    ((data ?? []) as ProgramRow[])
      .filter((r) => r.slug && !skip.has(r.slug) && !isPastEnd(r.apply_end, r.deadline))
      .slice(0, limit)
      .map(toProgramRecord)
  );
}

/**
 * 지금 접수 중인 사업 중 분야가 맞는 것 — 계산기 결과 아래 "확인해 볼 만한 지원사업" 에 쓴다.
 * 마감이 지난 것·마감 문구가 지난 것은 빼고, 마감 임박 순(상시는 뒤)으로 돌려준다.
 * guide(준비서류)를 함께 읽어 카드마다 서류 요약을 붙인다 — 3건만 읽으므로 부담이 작다.
 */
export async function listOpenProgramsByCategories(
  categories: string[],
  limit = 3
): Promise<ProgramRow[]> {
  const cats = categories.filter(Boolean);
  if (!cats.length) return [];
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select(`${PROGRAM_LIST_COLUMNS},apply_end,guide`)
    .in("category", cats)
    .in("status", VISIBLE_STATUS)
    .or(openEndFilter())
    .order("apply_end", { ascending: true, nullsFirst: false })
    .order("created_at", { ascending: false })
    .limit(limit * 4);
  if (error) return [];
  const rows = (data ?? []) as unknown as (ProgramRow & { apply_end?: string | null })[];
  return rows
    .filter((r) => !!r.slug)
    .filter((r) => !isPastEnd(r.apply_end, r.deadline))
    .slice(0, limit);
}

/**
 * 상세 페이지 하단의 "같은 지역"·"이런 지원사업도" 칸 재료를 한 번에.
 *
 * 2026-11-25 이전에는 상세 페이지 서버 렌더가 이 세 조회(같은 지역 80행 + 같은 분야 + 폴백)를
 * 매번 하고 카드 4~8장을 서버 HTML 에 그렸다. 그 무게가 Workers 무료 플랜 CPU 10ms 를 넘겨
 * 일부 글(142건 중 21건)의 ISR 재생성이 계속 실패하고 캐시가 STALE 에 고정됐다.
 * 지금은 이 함수를 **API 라우트(/api/post/related)** 에서만 부르고, 페이지는 브라우저에서 받아 그린다.
 * (본문·제목·한눈에 보기·FAQ·자격 확인 같은 SEO 본문은 그대로 서버 HTML 에 남는다)
 */
export async function listDetailRelated(args: {
  slug: string;
  category?: string | null;
  region?: string | null;
  district?: string | null;
  /** 지금 글의 제목 — 추천 점수의 "핵심 키워드"로 쓴다 (브라우저가 넘긴다) */
  keywords?: string[];
  limit?: number;
}): Promise<{ same: ProgramRecord[]; related: ProgramRecord[] }> {
  const limit = args.limit ?? 4;
  // "같은 교육청에서 볼 수 있는 다른 자료"는 마감임박 순 목록 그대로,
  // "이런 자료도 있어요"는 네 사이트 공통 점수식(lib/recommend.ts)으로 고른다.
  const [same, related] = await Promise.all([
    args.region ? listSameRegionPrograms(args.region, args.district, args.slug, limit) : Promise.resolve([]),
    recommendPrograms(
      {
        category: args.category,
        region: args.region,
        district: args.district,
        keywords: args.keywords ?? [],
        excludeSlugs: [args.slug],
      },
      limit
    ),
  ]);
  // 같은 자료가 두 목록에 다 오르면 화면에 같은 카드가 두 번 보인다(2026-12-07: 36건뿐이라 후보가 모자라
  // '부산에서 받을 수 있는 다른 지원'과 '이런 자료도 있어요'가 겹쳤다). 먼저 나온 쪽(같은 지역)을 남긴다.
  const seen = new Set(same.map((rec) => rec.id));
  return { same, related: related.filter((rec) => !seen.has(rec.id)) };
}

// ── 비슷한 자료 추천 (네 사이트 공통 점수식) ─────────────────────

/** 추천 후보 조회용 즐 — 조회수(인기)와 마감일·키워드가 들어간다 */
const RECOMMEND_COLUMNS =
  "id,name,category,target,amount,summary,apply_method,deadline,apply_end,url,slug,region,district,status,views,created_at";

interface RecommendRow extends Omit<ProgramRow, "created_at"> {
  apply_end?: string | null;
  views?: number | null;
  created_at?: string | null;
}

/** DB 행 → 점수식 입력 (lib/recommend.ts 의 RecommendCandidate) */
function toRecommendCandidate(row: RecommendRow) {
  return {
    row,
    slug: row.slug,
    category: row.category,
    region: row.region,
    district: row.district,
    applicationEnd: row.apply_end ?? null,
    deadlineText: row.deadline,
    views: row.views ?? 0,
    createdAt: row.created_at ?? null,
    name: row.name,
    summary: row.summary ?? null,
  };
}

/**
 * 비슷한 자료 추천 — 아직 볼 수 있는 자료만 후보로 두고 점수식으로 고른다.
 * 상세 하단(API)과 마감된 자료 상단 안내가 같이 쓴다. 서버 부담을 줄이려 최근 300건만 읽는다.
 */
export async function recommendPrograms(seed: RecommendSeed, limit = 3): Promise<ProgramRecord[]> {
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select(RECOMMEND_COLUMNS)
    .in("status", VISIBLE_STATUS)
    .or(openEndFilter())
    .order("created_at", { ascending: false })
    .limit(300);
  if (error) return [];
  const rows = ((data ?? []) as unknown as RecommendRow[])
    .filter((r) => !isPastEnd(r.apply_end, r.deadline))
    .map(toRecommendCandidate);
  const picked = rankRecommendations(rows, seed, Math.max(limit, RECOMMEND_MIN));
  return withReviewCounts(picked.map((p) => toProgramRecord(p.row as unknown as ProgramRow)));
}

/**
 * 계산기 결과 아래 "내 교육청 자료 3~5건" — 가벼운 컬럼만 골라 읽는다.
 *
 * 계산기 페이지는 ISR(5분)이고 API(/api/calc/related)가 교육청이 바뀔 때만 부른다.
 * 80행을 읽어 정렬하던 상세용 조회(listSameRegionPrograms)와 달리, 여기서는 6행만 읽는다
 * — Workers 무료 플랜 CPU 를 아끼려는 것(계산기 초기 렌더는 서버 표만 그린다).
 */
export interface CalcRelatedProgram {
  name: string;
  slug: string;
  category: string | null;
  region: string | null;
  summary: string | null;
  applicationEnd: string | null;
  /**
   * 이 자료가 어디서 온 것인가 — 화면 문구를 "내 교육청 자료"로 고정하지 않기 위해 둔다.
   *   office  = 고른 교육청 자료
   *   national= 전국 공통(교육부·전국)
   *   other   = 다른 교육청 참고 자료
   * 2026-12-04: 부산을 골라도 전북·경기·충북 자료가 "부산교육청의 운영지침"으로 보이던 문제를 고쳤다.
   */
  origin: CalcRelatedOrigin;
}

export type CalcRelatedOrigin = "office" | "national" | "other";

export async function listCalcRelatedPrograms(args: {
  office?: string | null;
  categories: string[];
  limit?: number;
}): Promise<CalcRelatedProgram[]> {
  const categories = args.categories.filter(Boolean);
  if (!categories.length) return [];
  const limit = Math.min(Math.max(args.limit ?? 3, 1), 8);
  const columns = "name,slug,category,region,summary,apply_end,deadline";
  const today = kstToday();
  const rows: CalcRelatedProgram[] = [];
  const seen = new Set<string>();
  // 고른 교육청 — 별칭 표기를 약칭으로 맞춰 둔다
  const sido = args.office ? normalizeSido(args.office) : null;
  const wouldBeSido = sido && sido !== "전국" ? sido : null;

  const collect = (data: unknown) => {
    for (const row of (data ?? []) as (CalcRelatedProgram & { apply_end?: string | null; deadline?: string | null })[]) {
      if (!row.slug || seen.has(row.slug)) continue;
      const end = row.apply_end ?? row.applicationEnd ?? null;
      if (isPastEnd(end, row.deadline ?? null)) continue;
      seen.add(row.slug);
      // 이 자료가 고른 교육청 것인지, 전국 공통인지, 다른 교육청 참고인지 — 화면 문구가 이 값을 쓴다
      const region = row.region ? normalizeSido(row.region) : null;
      const origin: CalcRelatedOrigin =
        !region || region === "전국" ? "national" : wouldBeSido && region === wouldBeSido ? "office" : "other";
      rows.push({ ...row, applicationEnd: end, origin });
      if (rows.length >= limit) return;
    }
  };

  // ① 내 교육청 자료 — 지역 표기가 여러 가지라 별칭으로 묶는다
  if (wouldBeSido) {
    const { data } = await publicDb()
      .from("edu_programs")
      .select(columns)
      .in("category", categories)
      .in("region", sidoAliases(wouldBeSido))
      .in("status", VISIBLE_STATUS)
      .or(openEndFilter(today))
      .order("created_at", { ascending: false })
      .limit(limit);
    collect(data);
  }

  // ② 모자라면 전국 공통·다른 교육청 자료로 채운다 — 빈 칸으로 두면 계산기 아래가 허전하다
  if (rows.length < limit) {
    const { data } = await publicDb()
      .from("edu_programs")
      .select(columns)
      .in("category", categories)
      .in("status", VISIBLE_STATUS)
      .or(openEndFilter(today))
      .order("created_at", { ascending: false })
      .limit(limit * 3);
    collect(data);
  }
  return rows.slice(0, limit);
}

/**
 * 서식 다운로드 페이지의 "같은 교육청·같은 분야 자료" — 상세 페이지의 무거운 조회와 별개로,
 * 카드 3~5장에 필요한 컬럼만 읽는다.
 */
export async function listDownloadRecommendations(args: {
  region?: string | null;
  category?: string | null;
  excludeSlug: string;
  limit?: number;
}): Promise<ProgramRecord[]> {
  const limit = Math.min(Math.max(args.limit ?? 5, 1), 6);
  const rows: ProgramRecord[] = [];
  const seen = new Set<string>([args.excludeSlug]);
  const collect = (data: unknown) => {
    for (const row of (data ?? []) as ProgramRow[]) {
      if (!row.slug || seen.has(row.slug)) continue;
      seen.add(row.slug);
      rows.push(toProgramRecord(row));
      if (rows.length >= limit) return;
    }
  };
  const sido = args.region ? normalizeSido(args.region) : null;
  if (sido && sido !== "전국") {
    const { data } = await publicDb()
      .from("edu_programs")
      .select(PROGRAM_LIST_COLUMNS)
      .in("region", sidoAliases(sido))
      .in("status", VISIBLE_STATUS)
      .order("created_at", { ascending: false })
      .limit(limit);
    collect(data);
  }
  if (rows.length < limit && args.category) {
    const { data } = await publicDb()
      .from("edu_programs")
      .select(PROGRAM_LIST_COLUMNS)
      .eq("category", args.category)
      .in("status", VISIBLE_STATUS)
      .order("created_at", { ascending: false })
      .limit(limit * 2);
    collect(data);
  }
  return rows;
}

export async function listRelatedPrograms(
  category: string,
  excludeSlug: string,
  limit = 4
): Promise<ProgramRecord[]> {
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select(PROGRAM_LIST_COLUMNS)
    .eq("category", category)
    .neq("slug", excludeSlug)
    .in("status", VISIBLE_STATUS)
    .or(openEndFilter())
    .order("apply_end", { ascending: true, nullsFirst: false })
    .order("created_at", { ascending: false })
    .limit(limit);
  if (error) return [];
  return withReviewCounts(
    ((data ?? []) as unknown as ProgramRow[])
      .filter((r) => !isPastEnd(r.apply_end, r.deadline))
      .map(toProgramRecord)
  );
}

export async function listProgramsByRegion(
  sido: string,
  category: string | null,
  limit = 50
): Promise<ProgramRecord[]> {
  let query = publicDb()
    .from("edu_programs")
    .select(PROGRAM_LIST_COLUMNS)
    .in("region", sidoAliases(sido))
    .in("status", VISIBLE_STATUS)
    .or(openEndFilter());
  if (category) query = query.eq("category", category);

  const { data, error } = await query
    .order("apply_end", { ascending: true, nullsFirst: false })
    .order("created_at", { ascending: false })
    .limit(limit);
  if (error) throw new Error(`지역별 programs 조회 실패: ${error.message}`);
  return withReviewCounts(
    ((data ?? []) as unknown as ProgramRow[])
      .filter((r) => !isPastEnd(r.apply_end, r.deadline))
      .map(toProgramRecord)
  );
}

/** 분야 페이지 목록 — 마감 임박·최신 순 (지난 자료는 뺀다) */
export async function listProgramsByCategory(category: string, limit = 100): Promise<ProgramRecord[]> {
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select(PROGRAM_LIST_COLUMNS)
    .eq("category", category)
    .in("status", VISIBLE_STATUS)
    .or(openEndFilter())
    .order("apply_end", { ascending: true, nullsFirst: false })
    .order("created_at", { ascending: false })
    .limit(limit);
  if (error) throw new Error(`분야별 programs 조회 실패: ${error.message}`);
  return withReviewCounts(
    ((data ?? []) as unknown as ProgramRow[])
      .filter((r) => !isPastEnd(r.apply_end, r.deadline))
      .map(toProgramRecord)
  );
}

/**
 * 분야별 공개 건수 — 목록을 받지 않고 세기만 한다(사이트맵의 얇은 분야 판정용).
 * `listProgramsByCategory(...).length` 와 같은 조건·같은 상태 필터를 쓴다.
 */
export async function countVisibleProgramsByCategory(category: string): Promise<number> {
  const { count, error } = await publicDb()
    .from("edu_programs")
    .select("id", { count: "exact", head: true })
    .eq("category", category)
    .in("status", VISIBLE_STATUS);
  if (error) throw new Error(`분야별 programs 건수 조회 실패: ${error.message}`);
  return count ?? 0;
}

// ── bookmarks (찜) — 개인 데이터라 캐시 없는 db() 만 쓴다 ─────────

export async function listBookmarkIds(memberId: string): Promise<string[]> {
  const { data, error } = await db().from("edu_bookmarks").select("program_id").eq("member_id", memberId);
  if (error) throw new Error(`bookmarks 조회 실패: ${error.message}`);
  return (data ?? []).map((r: { program_id: string }) => r.program_id);
}

/** 찜 추가 — 없는 사업 id 는 FK 로 걸러지므로, 먼저 공개된 사업만 남긴다 */
export async function addBookmarks(memberId: string, programIds: string[]): Promise<void> {
  const ids = Array.from(new Set(programIds)).slice(0, 200);
  if (ids.length === 0) return;
  const { data: valid } = await db().from("edu_programs").select("id").in("id", ids).in("status", VISIBLE_STATUS);
  const rows = (valid ?? []).map((r: { id: string }) => ({ member_id: memberId, program_id: r.id }));
  if (rows.length === 0) return;
  const { error } = await db().from("edu_bookmarks").upsert(rows, { onConflict: "member_id,program_id", ignoreDuplicates: true });
  if (error) throw new Error(`bookmarks 저장 실패: ${error.message}`);
}

export async function removeBookmark(memberId: string, programId: string): Promise<void> {
  const { error } = await db().from("edu_bookmarks").delete().eq("member_id", memberId).eq("program_id", programId);
  if (error) throw new Error(`bookmarks 삭제 실패: ${error.message}`);
}

export interface BookmarkedProgram extends ProgramRecord {
  /** 마감 날짜 계산용 */
  applicationEnd: string | null;
  bookmarkedAt: string;
}

export async function listBookmarkedPrograms(memberId: string): Promise<BookmarkedProgram[]> {
  const { data, error } = await db()
    .from("edu_bookmarks")
    .select(`created_at, programs:edu_programs(${PROGRAM_LIST_COLUMNS},apply_end)`)
    .eq("member_id", memberId)
    .order("created_at", { ascending: false });
  if (error) throw new Error(`찜 목록 조회 실패: ${error.message}`);
  type Row = { created_at: string; programs: (ProgramRow & { apply_end: string | null }) | null };
  const records = ((data ?? []) as unknown as Row[])
    .filter((r) => r.programs)
    .map((r) => ({
      ...toProgramRecord(r.programs!),
      applicationEnd: r.programs!.apply_end,
      bookmarkedAt: r.created_at,
    }));
  return withReviewCounts(records);
}

/** 비회원 찜 — 브라우저에 저장된 id 로 카드 정보를 가져온다 (공개 컬럼만, 공개 상태만) */
export async function listProgramsByIds(ids: string[]): Promise<BookmarkedProgram[]> {
  const clean = Array.from(new Set(ids.filter((v) => /^[0-9a-f-]{8,64}$/i.test(v)))).slice(0, 50);
  if (clean.length === 0) return [];
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select(`${PROGRAM_LIST_COLUMNS},apply_end`)
    .in("id", clean)
    .in("status", VISIBLE_STATUS);
  if (error) throw new Error(`programs id 조회 실패: ${error.message}`);
  const rows = (data ?? []) as unknown as (ProgramRow & { apply_end: string | null })[];
  // 저장한 순서(최근 찜이 앞)를 지킨다
  const order = new Map(clean.map((id, i) => [id, i]));
  return withReviewCounts(
    rows
      .sort((a, b) => (order.get(a.id) ?? 0) - (order.get(b.id) ?? 0))
      .map((r) => ({ ...toProgramRecord(r), applicationEnd: r.apply_end, bookmarkedAt: "" }))
  );
}

/**
 * 지역 페이지의 카테고리별 건수.
 *
 * 성공하면 6개 분야 키를 모두 채워 돌려준다(자료가 없는 분야는 0) — 화면이 "0건 분야"를
 * 구분해 분야 탭에서 숨길 수 있게 하기 위함이다(2026-12-07). 조회가 실패하면 빈 객체({})를
 * 돌려주고, 화면은 그때 분야 탭을 예전처럼 모두 보여 준다(조회 실패를 "0건"으로 오해하지 않게).
 */
export async function countProgramsByCategoryInRegion(
  sido: string
): Promise<Record<string, number>> {
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select("category")
    .in("region", sidoAliases(sido))
    .in("status", VISIBLE_STATUS)
    .limit(1000);
  if (error) return {};
  const counts: Record<string, number> = {};
  for (const cat of CATEGORIES) counts[cat] = 0;
  ((data ?? []) as { category: string | null }[]).forEach((r) => {
    if (r.category) counts[r.category] = (counts[r.category] || 0) + 1;
  });
  return counts;
}

// ── 통계 (SQL 집계 RPC) ─────────────────────────────────────

export interface StatRow {
  category: string | null;
  region: string | null;
  cnt: number;
}

export async function fetchProgramStats(): Promise<StatRow[]> {
  // 2026-12-18: edu_program_stats RPC 는 status 만 보고 마감일이 지난 글(status 가 아직 expired 로 안 내려간 2건)까지
  // 세어 /api/stats(66) 가 목록·API(64)보다 2건 많았다. llms.txt 가 이 숫자를 인용하므로
  // 목록과 같은 조건(VISIBLE_STATUS + openEndFilter + isPastEnd)으로 직접 세어 기준을 하나로 둔다.
  const today = kstToday();
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select("category,region,apply_end,deadline")
    .in("status", VISIBLE_STATUS)
    .or(openEndFilter(today));
  if (error) throw new Error(`program_stats 조회 실패: ${error.message}`);
  type Row = { category: string | null; region: string | null; apply_end: string | null; deadline: string | null };
  const counts = new Map<string, StatRow>();
  for (const row of (data ?? []) as Row[]) {
    if (isPastEnd(row.apply_end, row.deadline)) continue;
    const key = `${row.category ?? ""}\u0000${row.region ?? ""}`;
    const current = counts.get(key);
    if (current) current.cnt += 1;
    else counts.set(key, { category: row.category, region: row.region, cnt: 1 });
  }
  return Array.from(counts.values());
}

// ── blog_posts 조회 ─────────────────────────────────────────

export async function findPostBySlug(slug: string): Promise<BlogPostRow | null> {
  const { data, error } = await publicDb()
    .from("edu_blog_posts")
    .select("*")
    .eq("slug", slug)
    .limit(1)
    .maybeSingle();
  if (error) throw new Error(`blog_posts 조회 실패: ${error.message}`);
  return (data as BlogPostRow | null) ?? null;
}

/** llms.txt 용 — 공개 지원사업 요약 목록 (최근 수집 순) */
export async function listProgramsForLlms(limit = 300): Promise<
  {
    name: string;
    slug: string;
    category: string | null;
    region: string | null;
    district: string | null;
    summary: string | null;
    /** llms.txt 줄에 마감을 병기한다(2026-12-07) */
    deadline: string | null;
    apply_end: string | null;
  }[]
> {
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select("name,slug,category,region,district,summary,deadline,apply_end")
    .in("status", VISIBLE_STATUS)
    .not("slug", "is", null)
    .or(openEndFilter())
    .order("collected_at", { ascending: false, nullsFirst: false })
    .limit(limit);
  if (error) throw new Error(`llms programs 조회 실패: ${error.message}`);
  type LlmsRow = { name: string; slug: string; category: string | null; region: string | null; district: string | null; summary: string | null; deadline: string | null; apply_end: string | null };
  return ((data ?? []) as LlmsRow[])
    .filter((r) => !isPastEnd(r.apply_end, r.deadline))
    .map(({ name, slug, category, region, district, summary, deadline, apply_end }) => ({
      name,
      slug,
      category,
      region,
      district,
      summary,
      deadline,
      apply_end,
    }));
}

/**
 * 사이트맵·빌드용 — 공개 중이고 **아직 볼 수 있는** 자료 slug·갱신일.
 * 마감된 자료(종료일이 지난 글)는 목록에서 빠지므로 사이트맵에도 넣지 않는다(색인 요청과 화면의 기준을 맞춘다).
 */
export async function listSitemapPrograms(): Promise<{ slug: string; lastmod: string | null }[]> {
  // 2026-11-25: 캐시 없는 db() → publicDb(). 사이트맵 라우트 자체가 만들어 둔 판이라 낡은 판 문제가 없다.
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select("slug,collected_at,source_updated_at,created_at,deadline,apply_end")
    .in("status", VISIBLE_STATUS)
    .not("slug", "is", null)
    .or(openEndFilter())
    .limit(5000);
  if (error) throw new Error(`사이트맵 programs 조회 실패: ${error.message}`);
  type SitemapRow = { slug: string; collected_at: string | null; source_updated_at: string | null; created_at: string | null; deadline: string | null; apply_end: string | null };
  return ((data ?? []) as SitemapRow[])
    .filter((r) => !isPastEnd(r.apply_end, r.deadline))
    .map((r) => ({ slug: r.slug, lastmod: r.collected_at || r.source_updated_at || r.created_at || null }));
}

export async function listPublishedPosts(
  limit = 1000
): Promise<{ slug: string | null; published_at: string | null }[]> {
  const { data, error } = await publicDb()
    .from("edu_blog_posts")
    .select("slug,published_at")
    .eq("status", "published")
    .order("published_at", { ascending: false })
    .limit(limit);
  if (error) return [];
  return (data ?? []) as { slug: string | null; published_at: string | null }[];
}

/** RSS·새 소식용 — 최근 등록 순 (name·summary·slug·created_at). 마감된 자료는 뺀다 */
export async function listRecentPrograms(limit = 30): Promise<(ProgramRecord & { createdAt: string | null })[]> {
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select(HUB_COLUMNS)
    .in("status", VISIBLE_STATUS)
    .or(openEndFilter())
    .order("created_at", { ascending: false })
    .limit(limit);
  if (error) throw new Error(`최근 programs 조회 실패: ${error.message}`);
  return ((data ?? []) as unknown as HubRow[])
    .filter((r) => !isPastEnd(r.apply_end, r.deadline))
    .map((r) => ({ ...toProgramRecord(r), createdAt: r.created_at ?? null }));
}

/**
 * 공개 자료를 마지막으로 다시 확인한 날(KST) — `/timeline`·`/compare` 의 "자료 갱신일"에 쓴다.
 *
 * 2026-12-12 점검: /timeline 은 `2026-11-30 확인`(12일 경과), /compare 행은 `확인 2026-12-02`(10일 경과)로
 * 보여 사이트가 멈쳤 것처럼 읽혔다. 내용의 근거 확인일(compare-pages 의 updated)은 지켜야 하지만,
 * "자료를 매일 다시 수집한다"는 사실은 함께 보여 줄 수 있다. 못 읽으면 null — 날짜를 지어내지 않는다.
 */
export async function latestProgramCheckedAt(limit = 5): Promise<string | null> {
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select("collected_at,refined_at")
    .in("status", VISIBLE_STATUS)
    .order("collected_at", { ascending: false })
    .limit(limit);
  if (error) return null;
  const stamps = ((data ?? []) as { collected_at?: string | null; refined_at?: string | null }[])
    .flatMap((row) => [row.refined_at, row.collected_at])
    .filter((value): value is string => !!value)
    .sort();
  return stamps.length ? kstDate(stamps[stamps.length - 1]) : null;
}

/**
 * 지금 볼 수 있는 자료 모음(/open) 재료 — 마감되지 않은 공개 자료를 마감임박 순으로 읽는다.
 * 배포 때 한 번 읽어 정적 HTML 로 만든다(revalidate=false). 홈·교육청 허브와 같은 기준(상태+종료일).
 */
export async function listOpenHubPrograms(limit = 600): Promise<ProgramRow[]> {
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select(HUB_COLUMNS)
    .in("status", VISIBLE_STATUS)
    .or(openEndFilter())
    .order("apply_end", { ascending: true, nullsFirst: false })
    .order("created_at", { ascending: false })
    .limit(limit);
  if (error) throw new Error(`볼 수 있는 programs 조회 실패: ${error.message}`);
  return byDeadline(
    ((data ?? []) as unknown as HubRow[]).filter((r) => !isPastEnd(r.apply_end, r.deadline))
  );
}

export type FreshKind = "new" | "refreshed";

/**
 * 새 소식 — '새 공고'(최근 days 일 안에 공고·접수가 시작된 사업)와 '새로 정리'(공고는 오래됐지만 사이트에 최근 올린 사업)를 나눈다.
 * 예전에는 사이트 등록일만 봐서 2025년 시작 사업·상시 제도가 '이번 주 새 지원' 으로 보였다.
 */
export async function listLatestAndClosing(days = 7): Promise<{
  fresh: (ProgramRecord & { kind: FreshKind })[];
  closing: (ProgramRecord & { dday: number })[];
  /** 목록은 30건에서 자르지만 건수는 전체 — 홈 '이번 주' 칸이 쓴다 */
  freshTotal: number;
  closingTotal: number;
}> {
  const { data, error } = await publicDb()
    .from("edu_programs")
    .select(HUB_COLUMNS)
    .in("status", VISIBLE_STATUS)
    .or(openEndFilter())
    .order("created_at", { ascending: false })
    .limit(1000);
  if (error) throw new Error(`새 소식 programs 조회 실패: ${error.message}`);
  // 마감된 자료는 '새 소식'에도 넣지 않는다 — status='expired' 와 종료일을 둘 다 본다
  const rows = ((data ?? []) as unknown as HubRow[]).filter((r) => !isPastEnd(r.apply_end, r.deadline));
  const cutoff = Date.now() - days * 864e5;
  const recentDate = (v?: string | null) => !!v && /^\d{4}-\d{2}-\d{2}/.test(v) && Date.parse(v.slice(0, 10)) >= cutoff;
  const isNew = (r: HubRow) => recentDate(r.apply_start) || recentDate(r.registered_at);
  const freshAll = rows
    .filter((r) => r.created_at && Date.parse(r.created_at) >= cutoff)
    .map((r) => ({ ...toProgramRecord(r), kind: (isNew(r) ? "new" : "refreshed") as FreshKind }))
    .sort((a, b) => (a.kind === b.kind ? 0 : a.kind === "new" ? -1 : 1));
  const fresh = freshAll.slice(0, 30);
  const closingAll = byDeadline(rows)
    .map((r) => {
      const end = deadlineEnd(r.apply_end, r.deadline);
      return { r, dday: end ? daysUntil(end) : null };
    })
    .filter((x): x is { r: HubRow; dday: number } => x.dday !== null && x.dday >= 0 && x.dday <= days);
  const closing = closingAll
    .slice(0, 30)
    .map(({ r, dday }) => ({ ...toProgramRecord(r), dday }));
  // 카드의 `후기 N` 배지 — 두 목록을 한 번에 세어 나눠 담는다(마감 임박·새 소식 목록에는 겹칠 수 있어 id 로 센다)
  const counted = await withReviewCounts([...fresh, ...closing]);
  return {
    fresh: counted.slice(0, fresh.length) as (ProgramRecord & { kind: FreshKind })[],
    closing: counted.slice(fresh.length) as (ProgramRecord & { dday: number })[],
    freshTotal: freshAll.length,
    closingTotal: closingAll.length,
  };
}

// ── 변경 이력 (gov-data publish/collect 가 기록) ─────────────────

export interface ProgramChange {
  field: string;
  before: string | null;
  after: string | null;
  changed_at: string;
}

/** 공개 중인 사업의 원문 변경 이력 — 최근 순 */
export async function listProgramChanges(programId: string, limit = 5): Promise<ProgramChange[]> {
  const { data, error } = await publicDb()
    .from("edu_program_changes")
    .select("field,before,after,changed_at")
    .eq("program_id", programId)
    .order("changed_at", { ascending: false })
    .limit(limit);
  if (error) return [];
  return (data ?? []) as ProgramChange[];
}

// ── refine_rules (2차 가공 규칙 — 운영자 화면이 읽고 쓴다, 개인 데이터 아님이지만 쓰기라 db()) ──

export interface RefineRuleRow {
  id: number;
  body: string;
  version: string;
  note: string | null;
  is_current: boolean;
  created_by: string | null;
  created_at: string;
}

export async function getCurrentRules(): Promise<RefineRuleRow | null> {
  const { data, error } = await db().from("edu_refine_rules").select("*").eq("is_current", true).limit(1).maybeSingle();
  if (error) throw new Error(`refine_rules 조회 실패: ${error.message}`);
  return (data as RefineRuleRow | null) ?? null;
}

export async function listRulesHistory(limit = 20): Promise<Omit<RefineRuleRow, "body">[]> {
  const { data, error } = await db()
    .from("edu_refine_rules")
    .select("id,version,note,is_current,created_by,created_at")
    .order("created_at", { ascending: false })
    .limit(limit);
  if (error) throw new Error(`refine_rules 이력 조회 실패: ${error.message}`);
  return (data ?? []) as Omit<RefineRuleRow, "body">[];
}

export async function getRulesVersion(id: number): Promise<RefineRuleRow | null> {
  const { data, error } = await db().from("edu_refine_rules").select("*").eq("id", id).maybeSingle();
  if (error) throw new Error(`refine_rules 버전 조회 실패: ${error.message}`);
  return (data as RefineRuleRow | null) ?? null;
}

/** 새 버전을 현재로 — 이전 현재 행은 이력으로 (MCP store.rules_insert 와 같은 순서) */
export async function saveRules(body: string, version: string, note: string, createdBy: string): Promise<RefineRuleRow> {
  const { error: demote } = await db().from("edu_refine_rules").update({ is_current: false }).eq("is_current", true);
  if (demote) throw new Error(`refine_rules 이전 버전 내리기 실패: ${demote.message}`);
  const { data, error } = await db()
    .from("edu_refine_rules")
    .insert({ body, version, note, is_current: true, created_by: createdBy })
    .select("*")
    .single();
  if (error) throw new Error(`refine_rules 저장 실패: ${error.message}`);
  return data as RefineRuleRow;
}

// ── 운영자 화면용 집계 (쓰기 없음, 캐시 없는 db() — 운영자는 최신 숫자를 봐야 한다) ──

export interface CollectRunRow {
  source: string | null;
  started_at: string;
  finished_at: string | null;
  inserted: number | null;
  updated: number | null;
  unchanged: number | null;
  errors: number | null;
  note: string | null;
}

export interface SourceStatusRow {
  source: string;
  /** ok | warn | blocked | failed */
  status: string;
  last_attempt: string | null;
  last_success: string | null;
  last_count: number | null;
  consecutive_failures: number;
  min_expected: number | null;
  note: string | null;
}

export interface AdminOverview {
  programs: { visible: number; refined: number; withGuide: number; closingSoon: number; byCategory: Record<string, number> };
  /** 실제 파이프라인이 기록하는 edu_collect_runs — 옛 staging/sync_state 는 아무도 쓰지 않았다 */
  collectRuns: CollectRunRow[];
  sourceStatus: SourceStatusRow[];
  members: { total: number; withProfile: number; emailNotify: number };
  rules: { version: string; created_at: string } | null;
  recentChanges: { program_id: string; name: string | null; field: string; changed_at: string }[];
}

/** 소스별 수집 상태 — /api/stats 의 source_status 와 /admin 이 같이 쓴다 (2026-12-20) */
export async function listSourceStatus(): Promise<SourceStatusRow[]> {
  return readSourceStatus(db());
}

/**
 * llms.txt 용 — 배포 때 만든 안내문에 들어가도록 공개 캐시 클라이언트로 읽는다 (2026-12-22).
 * db()(no-store)로 읽으면 정적 라우트가 매 요청 DB 를 보게 되므로 publicDb 의 캐시를 쓴다.
 */
export async function listSourceStatusForLlms(): Promise<SourceStatusRow[]> {
  return readSourceStatus(publicDb());
}

async function readSourceStatus(client: ReturnType<typeof db>): Promise<SourceStatusRow[]> {
  const { data, error } = await client
    .from("edu_source_status")
    .select("source,status,last_attempt,last_success,last_count,consecutive_failures,min_expected,note")
    .order("source", { ascending: true });
  if (error) return []; // 006 SQL 전이면 표가 없다 — 화면은 빈 목록으로 처리
  // 2026-12-27: 은퇴한 소스(jbe_budget 등)의 옛 상태 행은 거른다 — 마이그레이션 전에도 바로 사라져 보이게
  return activeSourceStatus((data ?? []) as SourceStatusRow[]);
}

export async function getAdminOverview(): Promise<AdminOverview> {
  const d = db();
  const today = kstToday();
  const weekLater = new Date(Date.now() + 9 * 3600e3 + 7 * 864e5).toISOString().slice(0, 10);
  const [programs, runs, sources, members, profiles, notify, rules, changes] = await Promise.all([
    // 2026-12-20: 라이브 목록과 같은 조건(VISIBLE_STATUS + openEndFilter + isPastEnd)으로 센다 —
    // 예전에는 상태만 세어 마감 지난 2행까지 63건으로 보였다(라이브 61건).
    d.from("edu_programs").select("category,summary,guide,apply_end,deadline").in("status", VISIBLE_STATUS).or(openEndFilter(today)).limit(5000),
    d.from("edu_collect_runs").select("source,started_at,finished_at,inserted,updated,unchanged,errors,note").order("started_at", { ascending: false }).limit(12),
    d.from("edu_source_status").select("source,status,last_attempt,last_success,last_count,consecutive_failures,min_expected,note").order("source", { ascending: true }),
    d.from("edu_members").select("id", { count: "exact", head: true }),
    d.from("edu_user_profiles").select("member_id", { count: "exact", head: true }),
    d.from("edu_members").select("id", { count: "exact", head: true }).eq("email_notify", true),
    d.from("edu_refine_rules").select("version,created_at").eq("is_current", true).maybeSingle(),
    d.from("edu_program_changes").select("program_id,field,changed_at,programs:edu_programs(name)").order("changed_at", { ascending: false }).limit(8),
  ]);
  const rows = ((programs.data ?? []) as { category: string | null; summary: string | null; guide: unknown; apply_end: string | null; deadline: string | null }[])
    .filter((r) => !isPastEnd(r.apply_end, r.deadline));
  const byCategory: Record<string, number> = {};
  let closingSoon = 0;
  for (const r of rows) {
    byCategory[r.category ?? "기타복지"] = (byCategory[r.category ?? "기타복지"] ?? 0) + 1;
    const end = deadlineEnd(r.apply_end, r.deadline);
    if (end && end >= today && end <= weekLater) closingSoon += 1;
  }
  type ChangeRow = { program_id: string; field: string; changed_at: string; programs: { name: string | null } | { name: string | null }[] | null };
  return {
    programs: { visible: rows.length, refined: rows.filter((r) => r.summary).length, withGuide: rows.filter((r) => r.guide).length, closingSoon, byCategory },
    collectRuns: (runs.error ? [] : (runs.data ?? [])) as CollectRunRow[],
    sourceStatus: sources.error ? [] : activeSourceStatus((sources.data ?? []) as SourceStatusRow[]),
    members: { total: members.count ?? 0, withProfile: profiles.count ?? 0, emailNotify: notify.count ?? 0 },
    rules: (rules.data as AdminOverview["rules"]) ?? null,
    recentChanges: ((changes.data ?? []) as unknown as ChangeRow[]).map((c) => ({
      program_id: c.program_id,
      name: Array.isArray(c.programs) ? c.programs[0]?.name ?? null : c.programs?.name ?? null,
      field: c.field,
      changed_at: c.changed_at,
    })),
  };
}
