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
 *  6) 급여·고용형태·근무시간도 페이지에 보이는 문장에서만 읽어 넣는다(2026-12-15) — 없으면 뺀다.
 *     구글 채용 rich result 와 AI 답변이 "얼마 받고 어떻게 일하는지"를 구조화 데이터에서 바로 읽는다.
 *  7) 고용형태 단서는 화면 칸(제목·'누가'·'얼마')뿐 아니라 **해설·첨부 발췌(guide)** 와 본문에서도 찾는다
 *     (2026-12-23) — 게시판 본문(content_html)에는 "교육공무직원"만 있고 실제 계약 형태
 *     ("무기계약", "기간제 근로자·무기계약직 대상 아님")는 첨부 공고문·해설에만 있는 공고가 있었다.
 */

import type { ProgramGuide } from "./program-guide";

export interface JobPostingInput {
  title: string;
  /**
   * 한 줄 요약 제목(guide.headline) — 원문 공문 제목이 길고 과목을 나열한 경우 화면·구조화 데이터에
   * 이 제목을 쓴다. 없으면 title 그대로 (2026-12-17).
   */
  headline?: string | null;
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
  /** 출처의 공고 번호(programs.source_id, 예: pen-job-1186648) — JobPosting.identifier */
  sourceId?: string | null;
  /**
   * 화면 '얼마' 칸(programs.amount) — 급여 문구. `baseSalary` 로 옮긴다 (2026-12-15).
   * 값은 페이지에 보이는 그 문장에서만 읽는다 — 없는 급여를 만들지 않는다.
   */
  amount?: string | null;
  /**
   * 화면 '누가' 칸(programs.target) — 고용형태·근무시간 낱말이 여기 붙는 공고가 많다
   * ("단시간 근로자", "주 20시간(1일 4시간)"). employmentType·workHours 의 첫 후보다.
   */
  target?: string | null;
  /**
   * 상세 해설(programs.guide → post.해설) — 첨부 공고문에서 읽은 발췌(attachmentExcerpt)·'한눈에 보기'·
   * 실무 체크포인트·FAQ. 고용형태 단서가 본문(content_html)이 아니라 여기에만 있는 공고가 있어
   * employmentType 판정에 함께 쓴다 (2026-12-23: 1187165 "무기계약", 1187166 "무기계약직 대상 아님").
   */
  guide?: ProgramGuide | null;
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
// 2026-12-20: 1186920 의 고용주가 부산광역시교육청으로 나왔다 — 본문의 실제 기관
// "부산광역시교육청학생예술문화회관 놀이마루" 에서 문화회관 같은 기관 접미사를 몰랐고,
// 앞줄의 교육청이 먼저 걸렸다. 접미사를 넓히면 긴 이름(…교육청학생예술문화회관)이 먼저 잡힌다.
const ORG_SUFFIX =
  "(?:초등학교|중학교|고등학교|특수학교|유치원|학교|교육지원청|교육청|도서관|진흥원|연수원|사무국|학원|문화회관|회관|수련원|박물관|미술관|체육관|복지관|교육원|정보원|연구원|센터|사업소)";
/** 학교·기관 이름 한 토막 — 띄어쓰기를 건너뛸 수 없으므로 바로 앞 낱말까지만 묶인다 */
const ORG_NAME = new RegExp(`([가-힣]{2,12}${ORG_SUFFIX})`);
/** 이름 앞에 붙은 연도 표기 — "2026학년도부산맹학교" 처럼 띄어쓰기 없이 붙은 경우를 걷어 낸다 */
const ORG_YEAR_PREFIX = /^(?:\d{4}\s*)?(?:학년도|년도|년)\s*/;
/**
 * 부서·장소 이름 — 기관 접미사(센터·실·부)가 붙어 ORG_NAME 에 걸려도 고용주가 아니다.
 *   2026-12-23: 1187158(장산중학교 자유학기제 개인위탁) 의 body "방문 접수 : 2층 교무센터1, 교육과정부"에서
 *   "교무센터"를 집어 hiringOrganization 이 "교무센터"가 됐다.
 */
const ORG_DEPARTMENT =
  /(?:교무센터|교무실|행정실|교육과정부|총무과|장서개발과|학생지원과|보건실|급식실|교무부|연구부|생활지도부|진로상담부|정보부|체육부|예술부|과학부|시설과|총무부|운영과|기획과|학생복지과|교육지원과|평생교육과|영양관리과|보건교실|상담실)/;
/**
 * 학교 약칭 — "모집(장산중)"·"방문(동성초 2층)" 꼴. 괄호·공백 경계 안의 "○○초/중/고"만 "○○초등학교"로 편다.
 *   1187158 은 제목에 "장산중"만 있고 본문에 부서명만 있어(교무센터) 약칭을 학교명으로 살린다.
 */
const ORG_SHORT_SCHOOL = /(?:^|[\s(])([가-힣]{2,5}(?:초|중|고))(?=[)\s,·]|$)/;

/**
 * 글에서 채용 기관(학교) 이름 하나 — 없으면 빈 문자열.
 *
 * 2026-12-20: 1186920(놀이마루 주차관리 자원봉사자)은 본문(content_html, 282자)에 기관명이 없고
 * 화면 요약문(description/summary) "부산광역시교육청학생예술문화회관 놀이마루가 …" 에만 있었다.
 * 그래서 요약문에서도 찾는다 — 제목 → 본문 → 요약문 → 담당 기관(fallback) 순.
 */
export function hiringOrgName(
  title: string,
  body?: string | null,
  fallback?: string | null,
  description?: string | null,
): string {
  for (const text of [title, body ?? "", description ?? ""]) {
    const raw = String(text ?? "").replace(/<[^>]+>/g, " ");
    if (!raw.trim()) continue;
    // 기관 접미사가 붙은 이름을 앞에서부터 — 교무센터·행정실 같은 부서는 건너뛴다 (2026-12-23)
    for (const match of raw.matchAll(new RegExp(ORG_NAME.source, "g"))) {
      const name = match[1].replace(ORG_YEAR_PREFIX, "").trim();
      if (name.length < 4 || ORG_DEPARTMENT.test(name)) continue;
      return name;
    }
    // 약칭("장산중") — 괄호·공백 경계 안에서만 "장산중학교"로 편다
    const short = raw.match(ORG_SHORT_SCHOOL);
    if (short) {
      const base = short[1];
      // "초"·"고" 는 "등학교"를, "중" 은 "학교"를 붙인다 (장산중 + 학교)
      return base.endsWith("중") ? `${base}학교` : `${base}등학교`;
    }
  }
  return String(fallback ?? "").trim() || "교육청";
}

/**
 * 급여(baseSalary) — 페이지 '얼마' 문구에서 읽는다.
 *
 *   "월 기본급 2,144,500원 + 급식비 160,000원"        → 2,144,500 MONTH
 *   "월급 1,200,000원(주휴 등 모든 수당 포함)"        → 1,200,000 MONTH
 *   "주당 수업시수 × 17주 × 시간당 36,000원"          → 36,000 HOUR
 *   "연봉 3,600만원" 처럼 만·억 단위는 숫자로 풀지 않는다(원 단위 금액만 읽는다)
 *
 * 읽는 순서: 연봉 → 월/기본급 → 일급 → 시급. 처음 걸린 것 하나만 쓴다(급여가 여럿이면 대표값).
 *
 * 2026-12-22: 자유학기 개인위탁·강사 공고의 급여 표기가 HOUR 정규식에 안 걸렸다.
 *   "강사료 시간당(45분) 35,000원"(pen_job:1187050) → 괄호가 끼면 숫자를 못 읽고
 *   "1차시당 30,000원"(pen_job:1187064) → '차시당' 낱말 자체가 없어 baseSalary 가 비었다.
 *   둘 다 수업 1회(45분)의 강사료라 unitText 는 HOUR 로 둔다 — 값은 원문 그대로.
 */
const SALARY_UNITS: { unit: "YEAR" | "MONTH" | "DAY" | "HOUR"; re: RegExp }[] = [
  { unit: "YEAR", re: /(?:연봉|연\s*급여|연\s*보수)\s*[:：]?\s*([\d,]{4,})\s*원/ },
  { unit: "MONTH", re: /(?:월급|월\s*기본급|월\s*급여|월\s*보수|기본급|매월|월)\s*[:：]?\s*([\d,]{4,})\s*원/ },
  { unit: "DAY", re: /(?:일급|일\s*보수|하루)\s*[:：]?\s*([\d,]{4,})\s*원/ },
  // "시간당(45분) 35,000원" — 단위 뒤 짧은 괄호(수업 시간)를 건너뛴다
  // 2026-12-24: "시간당 금 30,000원"(pen_job:1187307) — 단위와 숫자 사이 `금` 접두어를 건너뛴다
  { unit: "HOUR", re: /(?:시급|시간당|시간\s*급)\s*(?:\([^)]{1,12}\))?\s*[:：]?\s*(?:금\s*)?([\d,]{4,})\s*원/ },
  // "1차시당 30,000원"·"차시당 30,000원" — 수업 1차시 기준 강사료
  { unit: "HOUR", re: /(?:1?\s*차시|시간)\s*당\s*[:：]?\s*(?:금\s*)?([\d,]{4,})\s*원/ },
  // "40,000원/명"·"40,000원/시"·"40,000/명" — '원'이 없거나 단위가 뒤에 붙는 강사료 표 (2026-12-23 1187173)
  { unit: "HOUR", re: /([\d,]{4,})\s*원?\s*\/\s*(?:명|시|회|차시|교시)/ },
];

export function baseSalaryOf(text?: string | null): Record<string, unknown> | null {
  const raw = String(text ?? "").replace(/<[^>]+>/g, " ");
  if (!raw.trim()) return null;
  for (const { unit, re } of SALARY_UNITS) {
    const match = raw.match(re);
    if (!match) continue;
    const value = Number(match[1].replace(/,/g, ""));
    // 너무 작은 값(수당·교통비)은 급여가 아니다 — 단위마다 하한을 다르게 둔다
    const floor = unit === "HOUR" ? 5_000 : unit === "DAY" ? 30_000 : 100_000;
    if (!Number.isFinite(value) || value < floor) continue;
    return {
      "@type": "MonetaryAmount",
      currency: "KRW",
      value: { "@type": "QuantitativeValue", value, unitText: unit },
    };
  }
  return null;
}

/**
 * 고용형태(employmentType) — 제목·대상·급여 문구의 낱말로만 정한다.
 *   시간선택제·단시간·시간강사·주 N시간  → PART_TIME  (기간제라도 근무시간이 짧으면 이쪽이 먼저다)
 *   기간제·계약직·공무직·임기제·결원 대체 → TEMPORARY
 *   정규직·전일제                        → FULL_TIME
 *   그 밖의 강사 공고                     → PART_TIME  (2026-12-25)
 * 어느 낱말도 없으면 넣지 않는다(없는 고용형태를 만들지 않는다).
 */
// 2026-12-22: 자유학기 개인위탁·전공실기강사·스포츠클럽강사(pen_job:1187050·1187064·1187061·1187063)는
// 계약제 시간제 강사인데 employmentType 이 비었다. 강사 구분 낱말을 시간제로 읽는다.
// ("계약제교원"·"기간제"가 함께 있으면 아래 WEEKLY_HOURS 와 TEMPORARY_WORDS 순서를 따른다)
// 2026-12-25: pen_job:1187416(시민도서관 평생학습프로그램 강사 36명) — "평생학습프로그램 강사"도 시간제 강사.
const PART_TIME_WORDS =
  /(시간\s*선택제|시간제|단시간|시간\s*강사|파트\s*타임|방과후\s*강사|초단시간|개인\s*위탁|위탁\s*운영자|전공\s*실기\s*강사|스포츠클럽\s*강사|평생\s*학습(?:\s*프로그램)?\s*강사|(?:시간|전공|실기|스포츠클럽)\s*강사)/;
/** 주당 근무시간 — 36시간 미만이면 시간제(시간선택제)로 본다. "주 40시간"은 전일제 기준이라 해당 없음 */
const WEEKLY_HOURS = /주(?:당)?\s*(\d{1,3})\s*시간/;
const TEMPORARY_WORDS = /(기간제|계약제|계약직|공무직|임기제|결원\s*대체|대체\s*근무|한시적|촉탁|기간의\s*정함)/;
const FULL_TIME_WORDS = /(정규직|전일제|full[- ]?time)/i;
/**
 * 2026-12-23: 1187165(동성초 조리실무사 — 무기계약·정년퇴직일까지) 와 1187166(시민도서관 — 기간제 근로자,
 * 무기계약직 대상 아님) 이 employmentType 없이 나갔다.
 *   · 무기계약(정년까지)은 FULL_TIME — 단 "무기계약직 대상 아님"은 기간제다.
 *   · 기간제 근로자(법률 문구 "기간제 및 단시간근로자 보호 등에 관한 법률"은 걷어 내고 본다)
 */
const NOT_UNLIMITED_CONTRACT = /무기계약직?\s*대상\s*(?:아님|아니)/;
const LIMITED_CONTRACT = /기간제\s*근로자|기간의\s*정함이\s*있는/;
const UNLIMITED_CONTRACT = /무기계약/;
/** 법률 이름 안의 "단시간근로자"를 시간제 근무로 읽지 않는다 */
const STATUTE_NAMED = /기간제\s*및\s*단시간\s*근로자\s*보호\s*등에\s*관한\s*법률/g;

/**
 * 해설(ProgramGuide)에서 고용형태 판정에 쓸 문장만 펀다 — '한눈에 보기'(누가·얼마…), 첨부 발췌,
 * 실무 체크포인트(단계·비고·근거), 체크리스트·서류·실수·FAQ·사례.
 *
 * 2026-12-23 라이브 재검증: 1187165 의 "무기계약 확정" 은 실무 체크포인트 6단계·FAQ,
 * 1187166 의 "무기계약직 대상 아님" 은 실무 체크포인트 6단계 비고·첨부 발췌에만 있었다.
 * 페이지에 보이는 해설과 첨부 발췌에 있는 문장만 넘긴다 — 없는 낱말을 만들지 않는다.
 */
export function guideTextOf(guide?: ProgramGuide | null): string {
  if (!guide) return "";
  const parts: string[] = [];
  const add = (value: unknown) => {
    if (typeof value === "string" && value.trim()) parts.push(value);
  };
  add(guide.headline);
  add(guide.quick?.who);
  add(guide.quick?.amount);
  add(guide.quick?.when);
  add(guide.quick?.where);
  add(guide.quick?.schedule);
  add(guide.attachmentExcerpt);
  for (const item of guide.checklist ?? []) add(item);
  for (const item of guide.documents ?? []) add(item);
  for (const item of guide.mistakes ?? []) add(item);
  for (const item of guide.compare ?? []) {
    add(item.name);
    add(item.diff);
  }
  for (const item of guide.faq ?? []) {
    add(item.q);
    add(item.a);
  }
  for (const item of guide.examples ?? []) {
    add(item.case);
    add(item.reason);
  }
  const practice = guide.practice;
  if (practice) {
    add(practice.approvalNote);
    for (const step of practice.steps ?? []) {
      add(step.actor);
      add(step.action);
      add(step.system);
      add(step.note);
    }
    for (const doc of practice.docs ?? []) add(doc.name);
    for (const system of practice.systems ?? []) {
      add(system.system);
      add(system.path);
      add(system.note);
    }
    for (const basis of practice.basis ?? []) add(basis.quote);
    if (practice.season) {
      add(practice.season.vacation);
      add(practice.season.semesterStart);
      add(practice.season.note);
    }
  }
  return parts.join(" ");
}

export function employmentTypeOf(...texts: (string | null | undefined)[]): string | null {
  const text = texts
    .map((value) => String(value ?? "").replace(/<[^>]+>/g, " "))
    .join(" ")
    .replace(STATUTE_NAMED, " ");
  if (!text.trim()) return null;
  if (PART_TIME_WORDS.test(text)) return "PART_TIME";
  const weekly = Number(text.match(WEEKLY_HOURS)?.[1] ?? 0);
  if (weekly && weekly < 36) return "PART_TIME";
  if (NOT_UNLIMITED_CONTRACT.test(text) || LIMITED_CONTRACT.test(text)) return "TEMPORARY";
  if (UNLIMITED_CONTRACT.test(text)) return "FULL_TIME";
  if (TEMPORARY_WORDS.test(text)) return "TEMPORARY";
  if (FULL_TIME_WORDS.test(text)) return "FULL_TIME";
  return null;
}

/** 강사 공고의 마지막 판정 — 다른 고용형태 낱말이 **어디에도** 없을 때만 시간제로 본다 (2026-12-25).
 *
 * 2026-12-25: pen_job:1187416(시민도서관 평생학습프로그램 강사 36명)은 제목·대상·급여에
 * 기존 PART_TIME_WORDS 낱말이 없어 employmentType 이 비었다. "강사" 낱말이 보이면 시간제로 채운다.
 * "정규직 강사"·"기간제 강사"는 employmentTypeOf 가 먼저 잡으므로 여기까지 오지 않는다.
 * "강사료" 같은 금액 표기는 강사가 아니다(강사(?!료)).
 */
export function instructorTypeOf(...texts: (string | null | undefined)[]): string | null {
  const text = texts
    .map((value) => String(value ?? "").replace(/<[^>]+>/g, " "))
    .join(" ")
    .replace(STATUTE_NAMED, " ");
  return /강사(?!료)/.test(text) ? "PART_TIME" : null;
}

/**
 * 근무시간(workHours) — "주 20시간(1일 4시간)", "주 5일" 같은 **근무 분량** 표기만 옮긴다.
 * 시각 범위(09:00~16:00)는 접수 창구 시간인 경우가 많아 넣지 않는다 — 틀린 근무시간보다 빈 칸이 낫다.
 */
const HOURS_PATTERNS = [
  /주(?:당)?\s*\d{1,3}\s*시간/g,
  /1일\s*\d{1,2}\s*시간/g,
  /주\s*\d\s*일/g,
];

export function workHoursOf(text?: string | null): string | null {
  const raw = String(text ?? "").replace(/<[^>]+>/g, " ");
  if (!raw.trim()) return null;
  const found: string[] = [];
  for (const re of HOURS_PATTERNS) {
    // 같은 꼴은 첫 값만 — "영어 주 7시간, 수학 주 4시간"을 근무시간 두 개로 옮기면 읽는 쪽이 혼란스럽다
    const match = raw.match(re);
    if (!match) continue;
    const value = match[0].replace(/\s+/g, " ").trim();
    if (!found.includes(value)) found.push(value);
    if (found.length >= 2) break;
  }
  return found.length ? found.join(", ") : null;
}

/**
 * JobPosting 노드 — 채용 글이 아니거나, 마감일이 없거나, 마감이 지났으면 null.
 *   `today` 는 테스트용 (기본: 오늘, KST).
 */
export function jobPostingJsonLd(input: JobPostingInput, today: string = kstToday()): Record<string, unknown> | null {
  const rawTitle = String(input.title ?? "").replace(/\s+/g, " ").trim();
  const heading = String(input.headline ?? "").replace(/\s+/g, " ").trim();
  const title = heading || rawTitle;
  // 원문 제목으로 채용 글이 아닌 글도, 요약 제목이 채용 낱말을 담으면 채용 공고로 본다(반대 방향도)
  const jobLike = (text: string) =>
    isJobPosting(text, input.docType, { sourceCode: input.sourceCode });
  if (!jobLike(rawTitle) && !jobLike(title)) return null;
  const end = (input.validThrough ?? "").slice(0, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(end)) return null;
  if (end < today) return null; // 마감 지난 글은 채용 정보가 아니다
  const area = [input.region, input.district]
    .map((value) => String(value ?? "").trim())
    .filter((value) => value && value !== "전국");
  const posted = (input.datePosted ?? "").slice(0, 10);
  // datePosted 는 JobPosting 필수값이다 — 모르면 만들지 않고, 이 글에는 마크업을 붙이지 않는다
  if (!/^\d{4}-\d{2}-\d{2}$/.test(posted)) return null;
  // 제목 → 본문 → 요약문(description) 순으로 채용 기관을 찾는다 (2026-12-20: 1186920)
  const orgName = hiringOrgName(rawTitle, input.body, input.organization, input.description);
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
      name: orgName,
    },
    // 공고 식별자 — 같은 채용 공고가 여러 곳에 실려도 하나로 알아보게 (2026-12-17)
    ...(input.sourceId
      ? {
          identifier: {
            "@type": "PropertyValue",
            name: orgName,
            value: String(input.sourceId),
          },
        }
      : {}),
    // 이 사이트에서 직접 접수하지 않는다 — 교육청 원문·채용 페이지로 가서 지원한다 (2026-12-17)
    directApply: false,
    jobLocation: {
      "@type": "Place",
      address: {
        "@type": "PostalAddress",
        addressCountry: "KR",
        ...(area[0] ? { addressRegion: area[0] } : {}),
        ...(area[1] ? { addressLocality: area[1] } : {}),
      },
    },
    // 급여·고용형태·근무시간 — 페이지에 있는 문장에서만 (2026-12-15). 없으면 칸 자체를 넣지 않는다.
    ...(() => {
      const salary = baseSalaryOf(input.amount);
      return salary ? { baseSalary: salary } : {};
    })(),
    ...(() => {
      // 화면 칸(제목·'누가'·'얼마')에서 먼저, 비면 해설·첨부 발췌(guide) → 본문 공고문 순으로 읽는다.
      // 1187165 "무기계약", 1187166 "기간제 근로자·무기계약직 대상 아님" 은 content_html 이 아니라
      // 해설(실무 체크포인트·FAQ)과 첨부 발췌에만 있었다 (2026-12-23 라이브 재검증).
      // 해설에 "교육공무직원"과 "무기계약"이 함께 있어도 employmentTypeOf 우선순위가
      // 무기계약(FULL_TIME)을 공무직(TEMPORARY)보다 먼저 본다.
      const type =
        employmentTypeOf(title, input.target, input.amount) ??
        employmentTypeOf(guideTextOf(input.guide)) ??
        employmentTypeOf(input.body) ??
        instructorTypeOf(title, input.target, input.amount, guideTextOf(input.guide), input.body);
      return type ? { employmentType: type } : {};
    })(),
    ...(() => {
      // 근무시간은 '얼마'·'누가' 칸에서 먼저 — 본문은 공고문 전체라 더 멀리서 찾는다
      const hours = workHoursOf(input.amount) ?? workHoursOf(input.target) ?? workHoursOf(input.body);
      return hours ? { workHours: hours } : {};
    })(),
  };
}

/** 오늘 날짜(KST) — 서버·브라우저 어디서 돌아도 같은 날짜 */
export function kstToday(now: Date = new Date()): string {
  return new Date(now.getTime() + 9 * 3600e3).toISOString().slice(0, 10);
}
