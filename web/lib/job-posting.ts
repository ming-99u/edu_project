/**
 * 채용 글의 구조화 데이터(JobPosting) — 기간제 교원·교육공무직 채용 공고만.
 *
 * 2026-12-08 점검: 교원모아에는 기간제·공무직 채용 공고도 올라오는데, 모든 글에 같은
 * GovernmentService/Article 마크업만 있어 채용 정보로 읽히지 않았다. 구글 채용 검색·AI 답변이
 * "무엇을, 어디서, 언제까지" 뽑을 수 있게 JobPosting 을 함께 붙인다.
 *
 * 지키는 것
 *  1) 화면에 실제로 있는 채용 글만 — 제목에 채용·모집 낱말과 직종(기간제·공무직 등)이 함께 있어야 한다.
 *     지침·운영계획·매뉴얼(자료형)은 제외한다. 대상이 '기간제·공무직 맞춤형복지 운영계획'인 글을
 *     채용 공고로 마크업하면 검색 결과가 어긋난다. 다만 채용 게시판(pen_job·gne_job)에 올라온 글이면
 *     제목에 모집 낱말·직종이 없어도 채용 공고로 본다 — 그 게시판 자체가 채용 공고판이다(2026-12-11).
 *  2) 마감이 지난 글은 넣지 않는다 — 구글은 마감 지난 JobPosting 을 오류로 본다.
 *  3) 모집 기간(validThrough)을 못 읽는 글도 넣지 않는다 — JobPosting 에는 마감일이 필요하다.
 *  4) 원문에 없는 값(급여·고용형태·직무 내용)은 만들지 않는다. 아는 것만 채운다.
 *  5) hiringOrganization 은 제목·본문에 적힌 **채용 학교**를 먼저 쓴다 — 교육청을 고용주로 내보내면
 *     채용 검색에서 "부산광역시교육청이 이 학교 교사를 뽑는다"로 읽힌다(2026-12-12 점검).
 */

export interface JobPostingInput {
  title: string;
  /** 글 유형 — 파이프라인 guide.doc_type. 자료형(material)·서식형(form)은 채용 공고가 아니다 */
  docType?: string | null;
  /** 지역 (시·도·시군구) */
  region?: string | null;
  district?: string | null;
  /** 기관·부서 — hiringOrganization 의 마지막 후보(제목·본문에서 채용 기관을 못 찾았을 때) */
  organization?: string | null;
  /** 글 본문(HTML·텍스트) — 제목에 채용 기관이 없을 때 여기서 찾는다 */
  body?: string | null;
  /** 검색 결과 설명·요약 (JobPosting.description) */
  description?: string | null;
  /** 신청 마감일(YYYY-MM-DD) — 모집 기간을 못 읽었으면 null */
  validThrough?: string | null;
  /** 글 게시일(ISO) */
  datePosted?: string | null;
  /** 이 글의 주소 */
  url: string;
  /** 수집 소스 코드 — 채용 게시판이면 직종만 적은 제목도 채용 공고로 본다 */
  sourceCode?: string | null;
}

/**
 * 채용 게시판 소스 — 여기 올라온 글은 제목에 '채용·모집'이 없어도 채용 공고다.
 *   2026-12-11: 부산 학교인력채용(pen_job)의 "2027년 부산체육고등학교 수영장 안내원, 안전요원" 은
 *   모집 낱말도, 우리 직종 목록(기간제·공무직…)에 있는 낱말도 없어 JobPosting 이 빠졌다.
 *   게시판 자체가 채용 공고판이므로, 자료형(지침·서식)만 아니면 채용 글로 인정한다.
 */
export const JOB_BOARD_SOURCES = new Set(["pen_job", "gne_job"]);

/** 채용 글의 제목 표시 — "채용"·"모집" 같은 모집 낱말과 직종 낱말이 함께 있어야 한다 */
const JOB_ACTION = /(채용|임용|선발|모집|공개\s*모집|모집\s*공고|모집공고|구인)/;
const JOB_ROLE =
  /(기간제|계약제|교육공무직|공무직|실무사|교무실무|행정실무|전문가|강사|교사|교원|조리|돌봄|운전|시설관리|직원|근로자)/;
/** 자료형·서식형 낱말 — 채용 공고가 아니라 기준 문서다 */
const NOT_JOB = /(지침|운영\s*계획|운영계획|매뉴얼|편람|내규|규정|협약|해설|서식|양식|작성\s*요령|업무\s*처리|처리\s*기준)/;

/** 화면에 보이는 제목만으로 채용 글인지 — 자료형(guide.doc_type)이면 무조건 아니다 */
export function isJobPosting(
  title: string,
  docType?: string | null,
  options: { sourceCode?: string | null } = {},
): boolean {
  const text = String(title ?? "").replace(/\s+/g, " ").trim();
  if (!text) return false;
  if (docType === "material" || docType === "form") return false;
  if (NOT_JOB.test(text)) return false;
  if (JOB_ACTION.test(text) && JOB_ROLE.test(text)) return true;
  // 채용 게시판 글 — 직종만 적은 제목(수영장 안내원, 안전요원)도 채용 공고다
  return JOB_BOARD_SOURCES.has(String(options.sourceCode ?? "").trim());
}

/**
 * 채용 주체(hiringOrganization) — 공고 제목·본문에서 **실제 채용 기관(학교)** 을 먼저 찾는다.
 *
 * 2026-12-12 점검: 모든 채용 글의 고용주가 교육청이었다.
 *   제목 "2027년 부산체육고등학교 수영장 안내원, 안전요원" / hiringOrganization "부산광역시교육청"
 * 구글 채용 검색과 AI 답변은 hiringOrganization 을 "고용주"로 읽으므로, 제목에 있는 학교를 그대로 쓴다.
 * 학교명을 못 찾으면 지금처럼 담당 기관(교육청) 이름을 쓴다 — 원문에 없는 이름을 만들지 않는다.
 */
const ORG_SUFFIX =
  "(?:초등학교|중학교|고등학교|특수학교|유치원|학교|교육지원청|교육청|도서관|진흥원|연수원|사무국|학원)";
/** 학교·기관 이름 한 토막 — 띄어쓰기를 건너뛸 수 없으므로 바로 앞 낱말까지만 묶인다 */
const ORG_NAME = new RegExp(`([가-힣]{2,12}${ORG_SUFFIX})`);
/** 이름 앞에 붙은 연도 표기 — "2026학년도부산맹학교" 처럼 띄어쓰기 없이 붙은 경우를 걷어 낸다 */
const ORG_YEAR_PREFIX = /^(?:\d{4}\s*)?(?:학년도|년도|년)\s*/;

/** 글에서 채용 기관(학교) 이름 하나 — 없으면 빈 문자열 */
export function hiringOrgName(title: string, body?: string | null, fallback?: string | null): string {
  for (const text of [title, body ?? ""]) {
    const raw = String(text ?? "").replace(/<[^>]+>/g, " ");
    if (!raw.trim()) continue;
    const match = raw.match(ORG_NAME);
    if (!match) continue;
    const name = match[1].replace(ORG_YEAR_PREFIX, "").trim();
    if (name.length >= 4) return name;
  }
  return String(fallback ?? "").trim() || "교육청";
}

/**
 * JobPosting 노드 — 채용 글이 아니거나, 마감일이 없거나, 마감이 지났으면 null.
 *   `today` 는 테스트용 (기본: 오늘, KST).
 */
export function jobPostingJsonLd(input: JobPostingInput, today: string = kstToday()): Record<string, unknown> | null {
  if (!isJobPosting(input.title, input.docType, { sourceCode: input.sourceCode })) return null;
  const end = (input.validThrough ?? "").slice(0, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(end)) return null;
  if (end < today) return null; // 마감 지난 글은 채용 정보가 아니다
  const title = String(input.title).replace(/\s+/g, " ").trim();
  const area = [input.region, input.district]
    .map((value) => String(value ?? "").trim())
    .filter((value) => value && value !== "전국");
  const posted = (input.datePosted ?? "").slice(0, 10);
  // datePosted 는 JobPosting 필수값이다 — 모르면 만들지 않고, 이 글에는 마크업을 붙이지 않는다
  if (!/^\d{4}-\d{2}-\d{2}$/.test(posted)) return null;
  return {
    "@type": "JobPosting",
    "@id": `${input.url}#job`,
    title,
    description: String(input.description ?? title).slice(0, 500),
    url: input.url,
    datePosted: posted,
    validThrough: end,
    hiringOrganization: {
      "@type": "Organization",
      // 제목·본문에 있는 학교명 우선 — 없으면 담당 교육청(2026-12-12)
      name: hiringOrgName(title, input.body, input.organization),
    },
    jobLocation: {
      "@type": "Place",
      address: {
        "@type": "PostalAddress",
        addressCountry: "KR",
        ...(area[0] ? { addressRegion: area[0] } : {}),
        ...(area[1] ? { addressLocality: area[1] } : {}),
      },
    },
  };
}

/** 오늘 날짜(KST) — 서버·브라우저 어디서 돌아도 같은 날짜 */
export function kstToday(now: Date = new Date()): string {
  return new Date(now.getTime() + 9 * 3600e3).toISOString().slice(0, 10);
}
