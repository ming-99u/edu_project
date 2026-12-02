/**
 * 자료 상세 해설(programs.guide) — 2차 가공 때 채우는 선택 필드.
 *
 * 값은 사람이 아닌 가공 파이프라인(`pipeline/src/edu_data/refine.py`)이 넣으므로 화면에 쓰기 전에
 * 모양·길이를 한 번 거른다 (이상한 값은 버리고, 비면 해당 칸을 숨긴다).
 */
import { plainText } from "./site";
import { parsePractice, type ProgramPractice } from "./practice";

export interface ProgramGuide {
  /** 상단 4문장 — 누가 · 얼마 · 언제 · 어디서 */
  quick?: { who?: string; amount?: string; when?: string; where?: string };
  /**
   * 첨부(공고문·지침)에서 뽑은 요약 — 게시판 본문이 "붙임 참고" 한 줄인 글에서 내용을 보여 준다.
   * (파이프라인 refine.build_guide 의 attachment_summary)
   */
  attachmentSummary?: string;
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

/** DB jsonb → 화면용. 쓸 만한 내용이 하나도 없으면 null */
export function parseGuide(raw: unknown): ProgramGuide | null {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const g = raw as Record<string, unknown>;
  const q = (g.quick && typeof g.quick === "object" ? g.quick : {}) as Record<string, unknown>;
  const quick = { who: str(q.who, 200), amount: str(q.amount, 200), when: str(q.when, 200), where: str(q.where, 200) };
  const hasQuick = Object.values(quick).filter(Boolean).length >= 3; // 4문장 중 3개 이상일 때만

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
      const name = str(o.name, 100);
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

  const attachmentSummary = str(g.attachment_summary, 400);
  const guide: ProgramGuide = {
    ...(hasQuick ? { quick } : {}),
    ...(attachmentSummary ? { attachmentSummary } : {}),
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
  const filled = Object.values(guide).some((v) => v !== undefined);
  return filled ? guide : null;
}
