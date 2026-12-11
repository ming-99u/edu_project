import { categoryLabel } from "./constants";

/** 사이트 기본 정보 — URL·이름을 한 곳에서 관리 */
export const SITE_URL = (process.env.NEXT_PUBLIC_URL || "https://edu.mmooaa.com").replace(/\/$/, "");
export const SITE_NAME = "교원모아";
/**
 * 지금 자료를 모으고 있는 교육청 — 수집 소스(pipeline/src/edu_data/sources)에 있는 곳만.
 * 2026-12-04: "전국 17개 시·도교육청"이라고 쓰고 있었지만 실제로 모으던 곳은 6곳이었다.
 * 수집이 늘면 이 목록과 파이프라인 SOURCES 를 같이 고친다(화면 문구가 자동으로 따라온다).
 */
export const COLLECTED_OFFICES = ["서울", "경기", "인천", "부산", "충북", "경남", "전북", "제주"] as const;

/** 교육청 수집 범위 안내 — 첫 화면·소개·검색 결과가 같은 말을 하도록 한 곳에 둔다 */
export const COVERAGE_NOTE = `${COLLECTED_OFFICES.join("·")} 교육청의 공개 자료를 모으고 있고, 나머지 교육청도 게시판 구조를 확인하며 차례로 넓히고 있어요.`;

export const SITE_DESCRIPTION =
  "교육청마다 흩어진 교직원 복지·복무·수당·연수 자료를 한곳에 모아 쉽게 정리했어요. " + COVERAGE_NOTE;

// 시도 목록은 lib/regions.ts 가 소유한다 (URL 키·DB 표기·순서를 한 곳에서). 기존 import 경로를 위해 재수출
export { SIDO_LIST } from "./regions";

/** 분야별 고정 주소 페이지 (/category/[slug]) — 순서는 메인 아이콘 순서(색) 그대로 */
export interface CategoryPage {
  slug: string;
  /** DB category 값 */
  category: string;
  /** 화면에 보이는 이름 */
  label: string;
  /** 페이지 소개 (해요체) */
  intro: string;
  keywords: string[];
}

export const CATEGORY_PAGES: CategoryPage[] = [
  {
    slug: "welfare",
    category: "맞춤형복지",
    label: "맞춤형복지",
    intro: "복지점수·단체보험·건강검진·휴양시설처럼 교직원이 직접 고르고 쓰는 복지제도를 모았어요. 시·도교육청마다 운영계획과 점수 기준이 달라, 우리 교육청 기준을 찾아볼 수 있어요.",
    keywords: ["교직원 맞춤형복지", "복지점수", "복지포인트", "단체보험", "교직원 건강검진", "휴양시설"],
  },
  {
    slug: "leave",
    category: "복무·휴가",
    label: "복무·휴가",
    intro: "연가·병가·공가부터 육아휴직·가족돌봄휴가까지, 교직원 복무와 휴가 기준을 모았어요. 신청 절차와 증빙서류를 함께 확인할 수 있어요.",
    keywords: ["교원 복무", "교직원 연가", "병가", "육아휴직", "가족돌봄휴가", "특별휴가"],
  },
  {
    slug: "pay",
    category: "수당·급여",
    label: "수당·급여",
    intro: "정근수당·성과상여금·명절휴가비처럼 급여에 붙는 수당과 호봉·연금 기준을 모았어요. 지급 시기와 계산 기준을 원문으로 확인할 수 있어요.",
    keywords: ["교원 수당", "교직원 급여", "정근수당", "성과상여금", "호봉", "교원 연금"],
  },
  {
    slug: "training",
    category: "연수·자격",
    label: "연수·자격",
    intro: "자율연수·직무연수, 연구년, 학자금 지원처럼 교직원의 성장을 돕는 제도를 모았어요. 신청 자격과 지원 범위를 볼 수 있어요.",
    keywords: ["교원 연수", "자율연수", "직무연수", "연구년", "교직원 학자금", "교원 자격"],
  },
  {
    slug: "contract",
    category: "기간제·공무직",
    label: "기간제·공무직",
    intro: "기간제교원과 교육공무직원에게 따로 적용되는 복지·복무·임금 지침을 모았어요. 단체협약과 노무 매뉴얼처럼 현장에서 자주 찾는 자료도 함께 볼 수 있어요.",
    keywords: ["기간제교원", "교육공무직원", "교육공무직 복지", "단체협약", "노무 매뉴얼", "무기계약"],
  },
  {
    slug: "partner",
    category: "제휴·생활",
    label: "제휴·생활",
    intro: "교직원공제회·사학연금과 금융·숙박·상담 제휴처럼 일상에 도움이 되는 혜택을 모았어요. 이용 조건과 신청 방법을 확인할 수 있어요.",
    keywords: ["교직원공제회", "사학연금", "교직원 제휴", "교원 마음건강", "교직원 할인", "교원 상담"],
  },
];

export function categoryPageBySlug(slug: string): CategoryPage | undefined {
  return CATEGORY_PAGES.find((c) => c.slug === slug);
}

export function categoryPageByCategory(category: string): CategoryPage | undefined {
  return CATEGORY_PAGES.find((c) => c.category === category);
}

/** 마크다운 기호(**굵게**, `코드`)를 걷어낸 평문 */
export function plainText(s: string | null | undefined): string {
  return (s ?? "")
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/__(.+?)__/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/^\s*[-•]\s+/gm, "")
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * 제목에 섞인 파일명 흔적(밑줄)을 걷어낸다 — "공무원결원대체(시설관리실무사_기간제) 채용".
 *
 * 2026-12-11: 게시판 제목에 첨부 파일명을 붙여 넣은 글이 있어, H1·목록 카드·RSS 제목에
 * `시설관리실무사_기간제` 처럼 밑줄이 그대로 나갔다. 밑줄 앞뒤 중 한쪽이라도 한글이면 빈칸으로 바꾸고,
 * 영문만으로 된 `a_b` 같은 코드는 그대로 둔다.
 */
export function tidyTitle(s: string | null | undefined): string {
  return String(s ?? "")
    // 밑줄 앞뒤 중 한쪽이라도 한글이면 파일명 흔적이다 — `a_b` 같은 영문 코드는 건드리지 않는다
    .replace(/(?<=[가-힣])\s*_\s*|\s*_\s*(?=[가-힣])/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

/** 메타 설명용 — 평문화 후 길이 제한 */
export function metaDescription(s: string | null | undefined, max = 150): string {
  const t = plainText(s);
  return t.length > max ? t.slice(0, max - 1) + "…" : t;
}

/**
 * 운영자 정보 — 소개·문의·개인정보처리방침·약관이 함께 쓴다.
 * 배포 환경변수로 채운다. 비어 있으면 화면에 "준비 중"으로 보인다.
 */
export const OPERATOR = {
  /** 운영자 이름 또는 상호 */
  name: process.env.NEXT_PUBLIC_OPERATOR_NAME || "evan",
  /** 문의·개인정보 보호책임자 연락 이메일 */
  email: process.env.NEXT_PUBLIC_CONTACT_EMAIL || "",
};

/** 신뢰 페이지 4종 — 푸터·사이트맵이 같은 목록을 쓴다 */
export const TRUST_PAGES = [
  { href: "/about", label: "서비스 소개" },
  { href: "/contact", label: "문의·오류 신고" },
  { href: "/terms", label: "이용약관" },
  { href: "/privacy", label: "개인정보처리방침" },
] as const;

/** 방침·약관 시행일 — 내용을 바꾸면 함께 고친다 */
export const POLICY_EFFECTIVE_DATE = "2026-11-30";

/** 카테고리 이름을 URL 슬러그로 — 사이트맵·푸터가 쓴다 */
export function categorySlug(category: string): string {
  return CATEGORY_PAGES.find((c) => c.category === category)?.slug ?? "";
}

export { categoryLabel };
