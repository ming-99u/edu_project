/**
 * 자료 상세 해설(programs.guide) — 2차 가공 때 채우는 선택 필드.
 *
 * 값은 사람이 아닌 가공 파이프라인(`pipeline/src/edu_data/refine.py`)이 넣으므로 화면에 쓰기 전에
 * 모양·길이를 한 번 거른다 (이상한 값은 버리고, 비면 해당 칸을 숨긴다).
 */
import { plainText } from "./site";
import { parsePractice, type ProgramPractice } from "./practice";
import { guideDeadlineLabel, type DocKind, type GuideDeadline } from "./doc-type";

export interface ProgramGuide {
  /**
   * 한 줄 요약 제목 — 2차 가공이 원문 공문 제목(과목 나열·발췌로 70~98자)을 다듬어 쓴 제목.
   * 화면 H1·검색 제목(metadata)·채용 구조화 데이터(JobPosting.title)에서 원문 제목보다 먼저 쓴다 (2026-12-17).
   */
  headline?: string;
  /**
   * 글 유형 — 공고형(notice) · 자료형(material) · 서식형(form). 파이프라인 refine.doc_kind 가 판정한다.
   * 화면은 이 값으로 기간 칸 이름·요약 칸 제목·"원문 핵심 요약" 모드를 고른다.
   */
  docType?: DocKind;
  /**
   * 자료형인데 실무 절차(practice)가 없을 때 — 억지 빈 칸 대신 원문 첨부에서 읽은 요약을 본문처럼 보여 준다.
   * (파이프라인 refine.build_guide 의 summary_mode = "source")
   */
  summaryMode?: "source";
  /** 지침 본문에 적힌 명시적 마감일 — "청구 마감 2026. 12. 15." 같은 줄 (lib/doc-type.ts periodValue) */
  deadline?: GuideDeadline;
  /** 상단 4문장 — 누가 · 얼마 · 언제 · 어디서. schedule 은 채용 공고의 면접·전형 일정(2026-12-07) */
  quick?: { who?: string; amount?: string; when?: string; where?: string; schedule?: string };
  /**
   * 첨부(공고문·지침)에서 읽은 보조 원문 발췌 — 파일명·목차·쪽번호를 걷어낸 1,200~1,500자.
   * 본문이 첨부 덤프였던 옛 글에서만 `<details>` 로 접어 보여 준다(기본 닫힘).
   * 목차 앞 3줄을 그대로 펼쳐 놓던 "첨부 지침에서 확인한 내용" 칸은 없앴다(2026-12-05).
   * (파이프라인 refine.build_guide 의 attachment_excerpt)
   */
  attachmentExcerpt?: string;
  /** 자격 체크리스트 (질문형) */
  checklist?: string[];
  /**
   * 체크리스트 항목의 관계 — all: 모두 해당해야 함(기본) / any: 이 중 하나에 해당하면 됨.
   * 사회통합프로그램(외국인등록증 보유 / 귀화자 / 국적취득 3년 이내)처럼 서로 다른 대상을 나열한 사업에
   * "모두 해당하면" 이라고 쓰면 대상인 사람이 자기는 아니라고 오해한다.
   */
  checklistMode?: "all" | "any";
  /** 필요 서류 */
  documents?: string[];
  /** 자주 하는 실수 */
  mistakes?: string[];
  /** 유사 제도 비교 */
  compare?: { name: string; diff: string; slug?: string }[];
  faq?: { q: string; a: string }[];
  /** 사례 — 원문 조건을 가상의 사람에게 적용한 결과 (대상 2 + 비대상 1 권장) */
  examples?: { case: string; eligible: boolean; reason: string }[];
  /** 원문 밖 사실을 보강할 때 단 공식 출처 */
  sources?: { label: string; url: string }[];
  /**
   * 실무 체크포인트 — 결재선·단계·서류·시기·NEIS 경로. 원문 첨부에서 뽑은 것만 담는다.
   * 파이프라인 guide.practice(버전 1). 모양은 lib/practice.ts 가 한 번 더 거른다.
   */
  practice?: ProgramPractice;
  /**
   * 관련 서식·공고문 다운로드 — 원문(복지로 basfrmList 등)이 준 링크. 상세 페이지 오른쪽 카드·본문 하단에
   * "관련 서식 · 공고문" 으로 나온다. 파일을 복사해 두지 않고 출처 사이트 주소로 바로 보낸다.
   * (파이프라인 guide.forms, 최대 8개)
   */
  forms?: ProgramForm[];
}

export interface ProgramForm {
  /** 파일 이름 (예: "2026년 청년월세 지원 신청서") */
  name: string;
  /** 다운로드할 주소 — https 만 */
  url: string;
}

/** 서식 다운로드 주소 — https 만. 자격증명·IP·로컬 주소는 받지 않는다 (파이프라인과 같은 기준) */
const IP_HOST = /^\d{1,3}(\.\d{1,3}){3}$/;

export function isFormUrl(url: string): boolean {
  try {
    const u = new URL(url);
    if (u.protocol !== "https:" || !u.hostname || u.username || u.password) return false;
    return u.hostname.includes(".") && u.hostname !== "localhost" && !IP_HOST.test(u.hostname);
  } catch {
    return false;
  }
}

/** 서식 이름이 실제 파일이 아닌 자리표시인가 — `첨부파일없음.hwp` 같은 줄은 버튼으로 내보내지 않는다 */
// 확장자·공백·문장부호를 뗀 이름으로 견준다 (파이프라인 normalize.py 와 같은 목록)
const FORM_PLACEHOLDER_NAMES = new Set([
  "첨부파일없음",
  "첨부파일없습니다",
  "첨부파일이없습니다",
  "첨부파일없슴",
  "첨부파일미첨부",
  "첨부없음",
  "첨부없습니다",
  "첨부없슴",
  "첨부파일",
  "파일없음",
  "서식없음",
  "서식없습니다",
  "별첨없음",
  "미첨부",
  "무첨부",
  "해당없음",
  "해당사항없음",
  "해당사항없슴",
  "없음",
  "na",
  "none",
  "null",
  "placeholder",
]);
const FORM_EXT = /\.(hwp|hwpx|hml|pdf|docx?|xlsx?|pptx?|zip|alz|7z|rar|txt|csv|jpe?g|png|gif|bmp|tiff?)$/i;
const FORM_NAME_NOISE = /[\s.,·、…\-_~'"“”‘’()[\]{}<>|/\\]+/g;

/**
 * 파일명 앞에 붙은 원문 기관 표식·꼬리표를 뗀 표시용 이름 — `★2026년 지침(2025.09.누리집).pdf`
 * 다운로드 화면 제목(H1)이 파일명 그대로여서 별표가 화면 맨 위에 보였다(2026-12-05).
 */
export function displayFormName(name: string): string {
  const raw = (name || "").trim();
  if (!raw) return "";
  // 앞머리 기호(★☆●○■□▶▷◆◇※·- 등)는 파일명의 표식이지 내용이 아니다
  let value = raw.replace(/^[\s★☆●○◎■□▶▷◆◇◈▪▫※·•\-–—_]+/, "");
  // 파일명 전체를 감싼 괄호([ … ])만 뗀다 — `[붙임1] 신청서.hwp` 의 대괄호는 이름의 일부다
  const wrapped = /^[\[(<]\s*(.+?)(\.(?:hwp|hwpx|hml|pdf|docx?|xlsx?|pptx?|zip|alz))\s*[\])>]\s*$/i.exec(value);
  if (wrapped) value = `${wrapped[1]}${wrapped[2]}`;
  // `(2025.09.누리집)`·`(홈페이지 게시용)` 같은 출처 꼬리표는 확장자 앞에서만 뗀다
  value = value
    .replace(/\s*\((?:\d{4}[.\-/]?\d{0,2}[^)]*|누리집|홈페이지[^)]*)\)\s*(?=\.(?:hwp|hwpx|hml|pdf|docx?|xlsx?|pptx?))/i, "")
    .replace(/\s{2,}/g, " ")
    .trim();
  return value || raw;
}

export function isPlaceholderFormName(name: string): boolean {
  const raw = (name || "").trim();
  if (!raw) return false;
  const key = raw.replace(FORM_EXT, "").replace(FORM_NAME_NOISE, "").toLowerCase();
  if (!key) return true;
  return FORM_PLACEHOLDER_NAMES.has(key) || FORM_PLACEHOLDER_NAMES.has(key.replace(/\d+$/, ""));
}

/** 공식 출처로 인정하는 도메인 — 블로그·뉴스 요약은 받지 않는다 (docs/content-quality.md 4항) */
const OFFICIAL_HOST = /(^|\.)(go\.kr|or\.kr|law\.go\.kr|bokjiro\.go\.kr|gov\.kr|work24\.go\.kr|k-startup\.go\.kr|youthcenter\.go\.kr|nhis\.or\.kr|nps\.or\.kr|kosaf\.go\.kr)$/;

export function isOfficialUrl(url: string): boolean {
  try {
    const u = new URL(url);
    return u.protocol === "https:" && OFFICIAL_HOST.test(u.hostname);
  } catch {
    return false;
  }
}

const str = (v: unknown, max: number): string | undefined => {
  if (typeof v !== "string") return undefined;
  const t = plainText(v);
  return t ? t.slice(0, max) : undefined;
};

const list = (v: unknown, max: number, each: number): string[] | undefined => {
  if (!Array.isArray(v)) return undefined;
  const out = v.map((x) => str(x, each)).filter((x): x is string => !!x).slice(0, max);
  return out.length ? out : undefined;
};

/**
 * '얼마' 값으로 쓸 수 있는 금액 문구 — 표 칸이 뒤집힌 조각은 빈 문자열.
 *
 * 2026-12-08 실제 카드: "급식비 월 만원15 월 만원16 원 인상10,000" (원문 표: 월 15만원 → 월 16만원, 인상 10,000원).
 * 파이프라인(refine.sane_amount)이 같은 규칙으로 amount 칸을 비우지만, 그 전에 저장된 값도
 * 화면에서 걸러야 한다 — 숫자·단위가 뒤집힌 문구는 읽는 사람을 헷갈리게 한다.
 */
const AMOUNT_TOKEN =
  /\d[\d,]*(?:\.\d+)?\s*(?:(?:억|조|천만|백만|만|천|백)\s*)*원|\d[\d,]*(?:\.\d+)?\s*(?:점|개월|시간|일|%)/;
const AMOUNT_BROKEN = /(?:만\s*원|천\s*원|억\s*원|원|점)\s*\d/;
/** 날짜 — 금액·일수가 아니다. "2026년 12월 9일"의 `일`을 일수로 읽어 금액으로 통과시켰다(2026-12-10) */
const AMOUNT_DATE = /(?:\d{4}\s*[.\-/년]\s*)?\d{1,2}\s*[.월]\s*\d{1,2}\s*일?/g;

/** 날짜를 걷어낸 뒤에도 금액·일수 토큰이 남는가 — 휴가 5~25일은 남고 "2026년 12월 9일"은 안 남는다 */
function hasAmountFigure(text: string): boolean {
  return AMOUNT_TOKEN.test(text.replace(AMOUNT_DATE, " "));
}

/** 쓸 수 있는 금액 문구만 — 깨졌거나 날짜뿐이거나 숫자가 없으면 "" */
export function saneAmountText(value: string | null | undefined): string {
  const text = str(value, 200);
  if (!text || AMOUNT_BROKEN.test(text) || !hasAmountFigure(text)) return "";
  return text;
}

/** 상세의 '얼마' 칸 — 깨진 값이면 "원문 확인", 아예 없으면 ""(그 줄을 그리지 않는다) */
export function displayAmountText(value: string | null | undefined): string {
  const text = str(value, 200);
  if (!text) return "";
  return saneAmountText(text) || "원문 확인";
}

/** DB jsonb → 화면용. 쓸 만한 내용이 하나도 없으면 null */
export function parseGuide(raw: unknown): ProgramGuide | null {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const g = raw as Record<string, unknown>;
  const q = (g.quick && typeof g.quick === "object" ? g.quick : {}) as Record<string, unknown>;
  const quick = {
    who: str(q.who, 200),
    amount: displayAmountText(q.amount as string | undefined),
    when: str(q.when, 200),
    where: str(q.where, 200),
    // 채용 공고의 면접·전형 일정 — 자격(누가)과 섞이지 않게 따로 받는다(파이프라인 quick.schedule)
    schedule: str(q.schedule, 240),
  };
  const docType: DocKind | undefined =
    g.doc_type === "notice" || g.doc_type === "material" || g.doc_type === "form" ? g.doc_type : undefined;
  // 공고형은 "누가·얼마·언제·어디서" 중 3개 이상일 때만 카드로 그린다. 자료형·서식형은 한 칸이라도 있으면 보여 준다 —
  //   지침은 생기는 칸이 적은 게 자연스럽고, 숨기면 첫 화면이 빈 것처럼 보인다(2026-12-05).
  const minQuick = docType && docType !== "notice" ? 1 : 3;
  const hasQuick = Object.values(quick).filter(Boolean).length >= minQuick;
  const summaryMode = g.summary_mode === "source" ? ("source" as const) : undefined;
  const deadline = (() => {
    const d = (g.deadline ?? {}) as Record<string, unknown>;
    const date = typeof d.date === "string" ? d.date.trim() : "";
    const label = str(d.label, 20);
    const text = str(d.text, 120);
    const parsed: GuideDeadline = { date, ...(label ? { label } : {}), ...(text ? { text } : {}) };
    return guideDeadlineLabel(parsed) ? parsed : undefined;
  })();

  const compare = Array.isArray(g.compare)
    ? g.compare
        .map((c) => {
          const o = (c ?? {}) as Record<string, unknown>;
          const name = str(o.name, 60);
          const diff = str(o.diff, 300);
          const slug = typeof o.slug === "string" && /^[\w가-힣-]{1,200}$/.test(o.slug) ? o.slug : undefined;
          return name && diff ? { name, diff, ...(slug ? { slug } : {}) } : null;
        })
        .filter((c): c is NonNullable<typeof c> => !!c)
        .slice(0, 4)
    : [];

  const faq = Array.isArray(g.faq)
    ? g.faq
        .map((f) => {
          const o = (f ?? {}) as Record<string, unknown>;
          const qq = str(o.q, 120);
          const a = str(o.a, 600);
          return qq && a ? { q: qq, a } : null;
        })
        .filter((f): f is NonNullable<typeof f> => !!f)
        .slice(0, 10)
    : [];

  const examples = Array.isArray(g.examples)
    ? g.examples
        .map((e) => {
          const o = (e ?? {}) as Record<string, unknown>;
          const c = str(o.case, 150);
          const reason = str(o.reason, 200);
          return c && reason && typeof o.eligible === "boolean" ? { case: c, eligible: o.eligible, reason } : null;
        })
        .filter((e): e is NonNullable<typeof e> => !!e)
        .slice(0, 4)
    : [];

  const sources = Array.isArray(g.sources)
    ? g.sources
        .map((x) => {
          const o = (x ?? {}) as Record<string, unknown>;
          const label = str(o.label, 60);
          const url = typeof o.url === "string" ? o.url.trim() : "";
          return label && isOfficialUrl(url) ? { label, url } : null;
        })
        .filter((x): x is NonNullable<typeof x> => !!x)
        .slice(0, 6)
    : [];

  // 실무 체크포인트 — 원문 첨부에서 뽑은 결재선·단계·서류·시기·시스템(lib/practice.ts)
  const practice = parsePractice(g.practice);

  // 관련 서식·공고문 — 이름과 주소가 다 있는 항목만, 같은 주소는 한 번만. https 가 아니거나
  // 이름이 자리표시(첨부파일없음.hwp 등)면 버린다
  const forms: ProgramForm[] = [];
  if (Array.isArray(g.forms)) {
    const seenFormUrls = new Set<string>();
    for (const x of g.forms) {
      const o = (x ?? {}) as Record<string, unknown>;
      const name = str(displayFormName(str(o.name, 200) ?? ""), 100);
      const url = typeof o.url === "string" ? o.url.trim() : "";
      if (!name || isPlaceholderFormName(name) || !isFormUrl(url) || seenFormUrls.has(url)) continue;
      seenFormUrls.add(url);
      forms.push({ name, url });
      if (forms.length >= 8) break;
    }
  }

  const checklist = list(g.checklist, 8, 150);
  const modeRaw = g.checklist_mode ?? g.checklistMode;
  const checklistMode: "all" | "any" = modeRaw === "any" ? "any" : "all";
  // 한 줄 요약 제목 — 원문 제목이 길어도 화면·검색에는 이 제목을 먼저 보여 준다 (2026-12-17)
  const headline = str(g.headline, 160);

  // 옛 해설(attachment_summary)은 받지 않는다 — 지침 PDF 의 목차 앞 3줄이 그대로 실려 있었다
  const attachmentExcerpt = str(g.attachment_excerpt, 2000);
  const guide: ProgramGuide = {
    ...(headline ? { headline } : {}),
    ...(docType ? { docType } : {}),
    ...(summaryMode ? { summaryMode } : {}),
    ...(deadline ? { deadline } : {}),
    ...(hasQuick ? { quick } : {}),
    ...(attachmentExcerpt ? { attachmentExcerpt } : {}),
    checklist,
    ...(checklist ? { checklistMode } : {}),
    documents: list(g.documents, 10, 120),
    mistakes: list(g.mistakes, 5, 250),
    ...(compare.length ? { compare } : {}),
    ...(faq.length ? { faq } : {}),
    ...(examples.length ? { examples } : {}),
    ...(sources.length ? { sources } : {}),
    ...(practice ? { practice } : {}),
    ...(forms.length ? { forms } : {}),
  };
  // 유형·모드·마감일 같은 표시용 값만 있는 해설은 "내용이 있는 해설"이 아니다 — null 을 돌려줘야
  // 상세 페이지의 원문 기반 칸(함정·서류·기준 변경) 폴백이 살아 있다
  const content = [guide.quick, guide.attachmentExcerpt, guide.checklist, guide.documents, guide.mistakes,
    guide.compare, guide.faq, guide.examples, guide.sources, guide.practice, guide.forms].some((v) => v !== undefined);
  return content ? guide : null;
}

/**
 * DB guide JSON 에서 한 줄 요약 제목만 꺼낸다 — parseGuide 가 null 을 돌려주는(다른 해설 칸이 없는)
 * 옛 글에서도 제목은 요약으로 보여 주기 위해서다 (2026-12-17). 없으면 빈 문자열.
 */
export function guideHeadline(raw: unknown): string {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return "";
  const value = (raw as Record<string, unknown>).headline;
  if (typeof value !== "string") return "";
  return plainText(value.replace(/<[^>]+>/g, " ")).trim().slice(0, 160);
}
