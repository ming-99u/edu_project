/**
 * 시·도교육청 표기 — 키·표시 순서·DB 표기 변형을 한 곳에서 관리한다.
 *
 * 키(약칭)는 URL(/region/경기)·화면·DB `programs.region` 에 쓰고, aliases 로
 * "경기" / "경기도교육청" / "경기도" 처럼 들어올 수 있는 표기를 모두 받는다.
 * 수집 파이프라인(`pipeline/src/edu_data/sources`)도 같은 약칭을 `region` 에 넣는다.
 *
 * "전국"은 교육부·공공기관·전국 공통 자료의 지역 값이다. 지역을 고르면
 * 그 교육청 자료 먼저, 전국 공통을 뒤에 붙여 보여 준다(lib/db.ts listPrograms).
 */

/** 약칭 → DB 에 실제로 들어있을 수 있는 표기들 (첫 항목이 약칭) */
export const SIDO_ALIASES: Record<string, string[]> = {
  서울: ["서울", "서울특별시교육청", "서울시교육청", "서울특별시"],
  경기: ["경기", "경기도교육청", "경기도"],
  인천: ["인천", "인천광역시교육청", "인천광역시"],
  부산: ["부산", "부산광역시교육청", "부산광역시"],
  대구: ["대구", "대구광역시교육청", "대구광역시"],
  광주: ["광주", "광주광역시교육청", "광주광역시"],
  대전: ["대전", "대전광역시교육청", "대전광역시"],
  울산: ["울산", "울산광역시교육청", "울산광역시"],
  세종: ["세종", "세종특별자치시교육청", "세종특별자치시"],
  강원: ["강원", "강원특별자치도교육청", "강원도교육청", "강원도", "강원특별자치도"],
  충북: ["충북", "충청북도교육청", "충청북도"],
  충남: ["충남", "충청남도교육청", "충청남도"],
  전북: ["전북", "전북특별자치도교육청", "전라북도교육청", "전라북도", "전북특별자치도"],
  전남: ["전남", "전라남도교육청", "전라남도"],
  경북: ["경북", "경상북도교육청", "경상북도"],
  경남: ["경남", "경상남도교육청", "경상남도"],
  제주: ["제주", "제주특별자치도교육청", "제주도", "제주특별자치도"],
  전국: ["전국", "교육부", "전국공통", "공통"],
};

/** 화면·URL 에 보이는 순서 (수도권 → 광역시 → 도 → 제주). 값은 SIDO_ALIASES 의 키와 같다 */
export const SIDO_LIST: string[] = [
  "서울", "경기", "인천", "부산", "대구", "광주", "대전",
  "울산", "세종", "강원", "충북", "충남", "전북", "전남",
  "경북", "경남", "제주",
];

/** 지역 필터의 첫 칸 — 전국 공통 자료만 보는 값 */
export const NATIONWIDE = "전국";

/** 17개 시·도교육청 + 전국 — 셀렉터·지도·사이트맵이 쓰는 전체 목록 */
export const REGION_OPTIONS: string[] = [NATIONWIDE, ...SIDO_LIST];

export const VALID_REGIONS = new Set(Object.keys(SIDO_ALIASES));

/** 약칭 → 교육청 이름 (푸터·지역 페이지 제목) */
export const EDUCATION_OFFICE: Record<string, string> = {
  서울: "서울특별시교육청",
  경기: "경기도교육청",
  인천: "인천광역시교육청",
  부산: "부산광역시교육청",
  대구: "대구광역시교육청",
  광주: "광주광역시교육청",
  대전: "대전광역시교육청",
  울산: "울산광역시교육청",
  세종: "세종특별자치시교육청",
  강원: "강원특별자치도교육청",
  충북: "충청북도교육청",
  충남: "충청남도교육청",
  전북: "전북특별자치도교육청",
  전남: "전라남도교육청",
  경북: "경상북도교육청",
  경남: "경상남도교육청",
  제주: "제주특별자치도교육청",
  전국: "교육부·전국 공통",
};

export function educationOffice(region: string): string {
  const key = normalizeSido(region);
  return key ? EDUCATION_OFFICE[key] : region;
}

/** 화면 표시명 — "경기" → "경기도교육청" */
export function regionLabel(region: string | null | undefined): string {
  if (!region) return "";
  return educationOffice(region);
}

/** DB 원본 표기·URL 값 → 약칭. 알 수 없는 값이면 null */
export function normalizeSido(raw: string): string | null {
  if (!raw) return null;
  if (VALID_REGIONS.has(raw)) return raw;
  for (const [short, aliases] of Object.entries(SIDO_ALIASES)) {
    if (aliases.includes(raw)) return short;
  }
  return null;
}

/** DB 조회용 — 어떤 표기로 들어와도 그 지역의 모든 표기를 돌려준다. 모르는 값이면 그 값 하나 */
export function sidoAliases(raw: string): string[] {
  const key = normalizeSido(raw);
  return key ? SIDO_ALIASES[key] : [raw];
}

/** 지역 링크 주소 — /region/경기 */
export function regionHref(region: string): string {
  return `/region/${encodeURIComponent(normalizeSido(region) ?? region)}`;
}
