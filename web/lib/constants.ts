/**
 * 공통 상수 (카테고리, 색상 등)
 */

export const CATEGORIES = ["맞춤형복지", "복무·휴가", "수당·급여", "연수·자격", "기간제·공무직", "제휴·생활"] as const;

export type Category = (typeof CATEGORIES)[number];

/** DB 값과 화면 이름이 다른 분류 — 표시명은 여기서만 바꾼다 (탭·카드·상세·분류 페이지가 모두 이걸 쓴다) */
export const CATEGORY_LABELS: Record<string, string> = {};

/** 분류의 화면 표시명. 모르는 값은 그대로 */
export function categoryLabel(category: string | null | undefined): string {
  return category ? (CATEGORY_LABELS[category] ?? category) : "";
}

/** 웜 뉴트럴 배경 위에서 명도가 고르게 읽히도록 맞춘 카테고리 색 */
export const CATEGORY_COLORS: Record<string, string> = {
  "맞춤형복지": "#2F6E5A",
  "복무·휴가": "#3B7392",
  "수당·급여": "#B07B1E",
  "연수·자격": "#75478C",
  "기간제·공무직": "#B84A63",
  "제휴·생활": "#7A6656",
};

/** 색·아이콘이 없는 값이 와도 카드가 깨지지 않게 */
export const DEFAULT_CATEGORY = "맞춤형복지";

/** 전체 포함 카테고리 목록 (UI 탭용) */
export const ALL_CATEGORIES = [
  { name: "전체", color: "#6B655D" },
  { name: "맞춤형복지", color: CATEGORY_COLORS["맞춤형복지"] },
  { name: "복무·휴가", color: CATEGORY_COLORS["복무·휴가"] },
  { name: "수당·급여", color: CATEGORY_COLORS["수당·급여"] },
  { name: "연수·자격", color: CATEGORY_COLORS["연수·자격"] },
  { name: "기간제·공무직", color: CATEGORY_COLORS["기간제·공무직"] },
  { name: "제휴·생활", color: CATEGORY_COLORS["제휴·생활"] },
] as const;

/**
 * 대상 필터 — 홈 맨 위의 교원 / 기간제교원 / 교육공무직 / 행정직 (2026-12-04).
 *
 * 자료에는 "대상" 칸(target)이 자유 문장이라 별도 코드값이 없다. 그래서 제목·대상에 늘 쓰이는
 * 말(기간제·교육공무직·행정직…)을 낱말로 찾는다. 교원은 거의 모든 자료에 해당해 '전체'와 비슷하지만,
 * 기간제·교육공무직 자료에 섞인 교원 전용 글을 걸러 볼 때 쓴다.
 */
export const AUDIENCES: { key: string; label: string; terms: string[] }[] = [
  { key: "teacher", label: "교원", terms: ["교원", "교사", "교직원"] },
  { key: "contract", label: "기간제교원", terms: ["기간제", "계약제", "시간강사"] },
  { key: "staff", label: "교육공무직", terms: ["교육공무직", "공무직", "무기계약", "실무사"] },
  { key: "admin", label: "행정직", terms: ["행정직", "지방공무원", "일반직", "행정실"] },
];

export function audienceByKey(key: string | null | undefined) {
  return key ? AUDIENCES.find((a) => a.key === key) ?? null : null;
}

/** 날짜 형식 검사 정규식 */
export const DATE_FORMAT_REGEX = /^\d{4}-\d{2}-\d{2}$/;
