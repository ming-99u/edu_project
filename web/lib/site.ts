import { categoryLabel } from "./constants";

/** 사이트 기본 정보 — URL·이름을 한 곳에서 관리 */
export const SITE_URL = (process.env.NEXT_PUBLIC_URL || "https://edu.mmooaa.com").replace(/\/$/, "");
export const SITE_NAME = "교원모아";
/**
 * 지금 자료를 모으고 있는 교육청 — 수집 소스(pipeline/src/edu_data/sources)에 있는 곳만.
 * 2026-12-04: "전국 17개 시·도교육청"이라고 쓰고 있었지만 실제로 모으던 곳은 6곳이었다.
 * 수집이 늘면 이 목록과 파이프라인 SOURCES 를 같이 고친다(화면 문구가 자동으로 따라온다).
 * 2026-12-27: 전북 재무과(jbe_budget) 은퇴 — 전북은 새로 모으는 7곳에서 빼고, 이미 공개된
 * 전북 자료 1건(jbe-budget-1140057)은 기존 자료로 보존해 보여 준다(PRESERVED_OFFICES).
 */
export const COLLECTED_OFFICES = ["서울", "경기", "인천", "부산", "충북", "경남", "제주"] as const;

/** 지금은 새로 모으지 않지만 기존 공개 자료를 그대로 보존해 보여 주는 교육청 (2026-12-27 전북) */
export const PRESERVED_OFFICES = ["전북"] as const;

/** 교육청 수집 범위 안내 — 첫 화면·소개·검색 결과가 같은 말을 하도록 한 곳에 둔다 */
export const COVERAGE_NOTE = `${COLLECTED_OFFICES.join("·")} 교육청의 공개 자료를 모으고 있고, ${PRESERVED_OFFICES.join("·")}은 기존 자료만 보존해 보여 드려요. 나머지 교육청도 게시판 구조를 확인하며 차례로 넓히고 있어요.`;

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

/** cleanSummary 비교에서 무시하는 낱말 — 어디에나 붙는 공문 낱말 */
const TITLE_STOPWORDS = new Set(
  "공고 안내 안내문 안내드립니다 안내합니다 자료 공지 게시 게시글 부 명 등 및 관련 첨부 붙임 위 건 내역 내용 사항 대하여 대해 드립니다 합니다 입니다 알림 알려드립니다 공문 시행 건의 안".split(
    " ",
  ),
);

/**
 * 카드·검색에 쓰는 요약 — 원문 상투어와 제목 중복을 걷어 낸다.
 *
 * 2026-12-12 점검: 배포된 DB 값 중에는 카드 리드가
 *   “2027학년도 대명여자고등학교 … 채용 공고 ※ 기타 자세한 사항은 공고문을 참조바랍니다.”
 * 처럼 제목을 되풀이하고 '공고문 참조'만 붙은 요약이 남아 있었다. 파이프라인(pipeline/normalize.py
 * tidy_summary)이 다음 수집부터 같은 규칙으로 정리하지만, 이미 공개된 글은 다음 배포·재수집 전까지
 * 옛 값을 들고 있으므로 화면에서도 같은 기준으로 걸러 낸다. 남는 게 없으면 빈 문자열 — 카드가
 * 지원대상으로 대신한다.
 */
export function cleanSummary(s: string | null | undefined, title?: string | null, max = 300): string {
  const squash = (value: string) => value.replace(/[\s.,·ㆍ\-–—()\[\]{}<>「」『』:;'"!?※☞*]/g, "");
  const filler = [
    /(?:※|☞|◈|●|○|\*)?\s*(?:기타\s*|그\s*밖\s*|그\s*외\s*)?(?:자세한|세부|구체적인)\s*(?:사항|내용|일정)[^.。\n]{0,40}?(?:참조|참고|확인)\s*(?:하시기\s*)?(?:바랍니다|바람|하세요|하십시오|주시기\s*바랍니다)?/g,
    /(?:[을를]\s*)?(?:※|☞|\*)?\s*(?:붙임|첨부(?:\s*파일)?)\s*(?:과|와|을|를|대로|의)?\s*(?:같이|참고|참조)[^.。\n]{0,20}/g,
    /\s*[（(]?\s*\d{1,2}\s*부\s*[)）]?\s*[.。]?\s*$/,
  ];
  let body = plainText(s);
  for (const pattern of filler) body = body.replace(pattern, " ");
  body = body.replace(/\s+([.。])/g, "$1").replace(/\s+/g, " ").trim().replace(/^[ ,;·ㆍ\-–—|:：]+/, "");

  const name = plainText(title);
  const target = squash(name);
  let cut = false;
  for (let i = 0; i < 3 && body && target.length >= 2; i += 1) {
    // 앞에서부터 글자를 세어 title 과 (띄어쓰기·문장부호만 다르게) 같은 머리를 잘라 낸다
    let consumed = 0;
    let end = -1;
    for (let index = 0; index < body.length; index += 1) {
      if (!/[\s.,·ㆍ\-–—()\[\]{}<>「」『』:;'"!?※☞*]/.test(body[index])) consumed += 1;
      if (consumed >= target.length) {
        if (squash(body.slice(0, index + 1)).startsWith(target)) end = index + 1;
        break;
      }
    }
    if (end < 0) break;
    body = body.slice(end).replace(/^[ ,;·ㆍ\-–—|:：]+/, "");
    cut = true;
    for (const pattern of filler) body = body.replace(pattern, " ");
    body = body.replace(/\s+/g, " ").trim();
  }

  if (!squash(body)) return "";
  if (cut && squash(body).length < 15) return "";
  if (name) {
    const words = new Set((body.match(/[가-힣A-Za-z]{2,}|\d{4}/g) ?? []).filter((word) => !TITLE_STOPWORDS.has(word)));
    const titleWords = name.match(/[가-힣A-Za-z]{2,}|\d{4}/g) ?? [];
    if (words.size && titleWords.length && [...words].every((word) => titleWords.some((t) => word.includes(t) || t.includes(word)))) {
      return "";
    }
  }
  return body.length > max ? `${body.slice(0, max - 1).trimEnd()}…` : body;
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
