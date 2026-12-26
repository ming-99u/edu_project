/**
 * 교직원 현장 후기·신청 팁 — 공개 블로그·커뮤니티 글을 읽고 **다시 쓴** 팁 (pipeline/reviews.py).
 *
 * 지키는 것
 *  1) 화면에 출처·원문 링크·"블로그 요약" 같은 말을 싣지 않는다(사용자 기준 2026-11-25).
 *     원문 출처는 DB(`edu_program_reviews.source_*`)에만 남기고, 웹은 공개 view
 *     (`edu_program_reviews_public`)에서 출처 칸을 뺀 값만 읽는다.
 *  2) 003_program_reviews.sql 을 실행하지 않은 DB 에서도 500 이 나지 않는다 — 빈 목록.
 *  3) 글은 파이프라인이 쓴다. 화면은 읽기만 한다(회원 글은 /community 게시판 쪽).
 */
import { DETAIL_STATUS } from "./program-status";
import { publicDb, PUBLIC_REVALIDATE, REVIEW_REVALIDATE } from "./supabase";
import { dropDeadReviewSlugs } from "./community-links";

export interface ProgramReview {
  id: string;
  program_id: string | null;
  program_name: string | null;
  program_slug: string | null;
  topic: string;
  /** tip = 신청·실무 팁 / review = 후기 */
  kind: string;
  voice: string | null;
  headline: string;
  body: string;
  /** rule = 파이프라인 규칙 각색 / ai = AI 2차 가공 */
  confidence: string;
  reviewed_at: string;
}

const COLUMNS =
  "id,program_id,program_name,program_slug,topic,kind,voice,headline,body,confidence,reviewed_at";

/** 주제 코드 → 화면 이름 (pipeline/reviews.py TOPICS 와 같다) */
export const REVIEW_TOPIC_LABELS: Record<string, string> = {
  "welfare-points": "맞춤형복지 점수",
  "group-insurance": "단체보험",
  "long-service-leave": "장기재직휴가",
  "study-leave": "학습휴가",
  "annual-leave": "연가",
  "childcare-hours": "육아시간",
  "fixed-term": "기간제교원",
};

export function reviewTopicLabel(code: string | null | undefined): string {
  if (!code) return "현장 팁";
  return REVIEW_TOPIC_LABELS[code] ?? "현장 팁";
}

/**
 * 주제별 계산기 — 공고에 붙지 않은 주제 팁(program_id null) 카드에 붙는 링크 (2026-12-26).
 * 공고 링크(`/post/<slug>`)가 없는 카드가 맨몸으로 뜨지 않게, 같은 주제의 계산기로 이어 준다.
 */
export const REVIEW_TOPIC_CALCULATORS: Record<string, { href: string; label: string }> = {
  "welfare-points": { href: "/calculator/welfare", label: "맞춤형복지 점수 계산기" },
  "childcare-hours": { href: "/calculator/childcare-time", label: "육아시간 계산기" },
  "annual-leave": { href: "/calculator/leave", label: "연가 일수 계산기" },
};

export function topicCalculator(code: string | null | undefined) {
  return code ? REVIEW_TOPIC_CALCULATORS[code] ?? null : null;
}

/** 팁 아래에 한 줄로 붙는 안내 — 출처를 밝히지 않되, 공식 정보가 아님을 분명히 한다 */
export const FIELD_TIPS_NOTE =
  "공개된 교직원 글을 읽고 다시 쓴 팁이에요. 금액·자격·기한은 공고 원문과 소속 교육청 안내를 확인하세요.";

/** 테이블·view 가 없을 때(003 이전) 조용히 빈 목록 — 로그는 한 번만 */
let warned = false;
function noteMissing(err: { code?: string; message?: string }) {
  if (warned) return;
  warned = true;
  console.warn("[reviews] 후기 테이블이 없습니다 — 003_program_reviews.sql 을 실행하면 켜집니다:", err.message);
}

function isMissingRelation(err: { code?: string; message?: string } | null): boolean {
  if (!err) return false;
  const code = err.code ?? "";
  return code === "42P01" || code === "PGRST205" || /does not exist|schema cache/i.test(err.message ?? "");
}

/** 공고 상세의 "현장 후기·신청 팁" — 최신순 */
export async function listProgramReviews(programId: string, limit = 4): Promise<ProgramReview[]> {
  if (!programId) return [];
  const { data, error } = await publicDb(PUBLIC_REVALIDATE)
    .from("edu_program_reviews_public")
    .select(COLUMNS)
    .eq("program_id", programId)
    .order("reviewed_at", { ascending: false })
    .limit(limit);
  if (error) {
    if (isMissingRelation(error)) noteMissing(error);
    else console.warn("[reviews] 공고 후기 조회 실패:", error.message);
    return [];
  }
  return (data ?? []) as unknown as ProgramReview[];
}

/** 실무 팁 게시판의 현장 팁 — 최신순 */
export async function listLatestReviews(limit = 8): Promise<ProgramReview[]> {
  const { data, error } = await publicDb(REVIEW_REVALIDATE)
    .from("edu_program_reviews_public")
    .select(COLUMNS)
    .order("reviewed_at", { ascending: false })
    .limit(limit);
  if (error) {
    if (isMissingRelation(error)) noteMissing(error);
    else console.warn("[reviews] 현장 팁 조회 실패:", error.message);
    return [];
  }
  return withLiveReviewSlugs((data ?? []) as unknown as ProgramReview[]);
}

/**
 * 내려간 자료를 가리키는 팁 링크(`/post/<slug>`)를 지운다.
 *
 * 2026-12-02 라이브: 게시판 글의 죽은 링크를 고친 뒤에도 `/community` 의 '현장 후기·신청 팁' 카드가
 * 이미 내려간 자료(`goe-press-2383700`)로 링크해 404 가 열렸다 — 후기 행에 복사해 둔 program_slug 는
 * 자료가 내려가도 남기 때문이다. 자료명은 글자로 남기고 링크만 지운다.
 * 조회가 실패하면 원래 값을 그대로 둔다 — 링크 하나 때문에 팁 목록을 깨뜨리지 않는다.
 */
async function withLiveReviewSlugs(rows: ProgramReview[]): Promise<ProgramReview[]> {
  if (!rows.some((row) => row.program_slug)) return rows;
  const ids = Array.from(new Set(rows.map((row) => row.program_id).filter((id): id is string => Boolean(id)))).slice(0, 60);
  if (!ids.length) return dropDeadReviewSlugs(rows, new Map<string, string | null>());
  const { data, error } = await publicDb(REVIEW_REVALIDATE).from("edu_programs").select("id,slug").in("id", ids).in("status", DETAIL_STATUS);
  if (error || !data) return rows;
  const live = new Map((data as { id: string; slug: string | null }[]).map((row) => [row.id, row.slug]));
  return dropDeadReviewSlugs(rows, live);
}

/** 목록 카드의 `현장 팁 N` 배지 — 공고 id 여러 개를 한 번에 센다
 * 기본은 후기용 5분 캐시(REVIEW_REVALIDATE). 화면 서버 렌더는 `{ revalidate: PUBLIC_REVALIDATE }` 를
 * 넘긴다(5분 fetch 가 섞이면 화면 캐시 TTL 이 5분으로 깎인다). `/api/community/counts` 는 0(캐시 없음).
 */
export async function countFieldTips(
  programIds: string[],
  opts: { revalidate?: number } = {},
): Promise<Record<string, number>> {
  const ids = [...new Set(programIds.filter(Boolean))].slice(0, 100);
  if (!ids.length) return {};
  const { data, error } = await publicDb(opts.revalidate ?? REVIEW_REVALIDATE)
    .from("edu_program_reviews_public")
    .select("program_id")
    .in("program_id", ids);
  if (error) {
    if (isMissingRelation(error)) noteMissing(error);
    return {};
  }
  const counts: Record<string, number> = {};
  for (const row of (data ?? []) as { program_id: string | null }[]) {
    if (row.program_id) counts[row.program_id] = (counts[row.program_id] ?? 0) + 1;
  }
  return counts;
}

/** 팁 한 줄 요약 — 카드 밖(목록·게시판)에서 쓴다. 문장이 잘려도 말이 되게 마침표에서 끊는다 */
export function tipExcerpt(body: string, max = 120): string {
  const text = String(body ?? "").replace(/\s+/g, " ").trim();
  if (text.length <= max) return text;
  const cut = text.slice(0, max);
  const end = Math.max(cut.lastIndexOf(". "), cut.lastIndexOf("다 "), cut.lastIndexOf("요 "));
  if (end >= 40) return cut.slice(0, end + 1).trim() + "…";
  // 마침표가 없으면 낱말 중간에서 끊지 않는다
  const space = cut.lastIndexOf(" ");
  return (space > 30 ? cut.slice(0, space) : cut).trim() + "…";
}
