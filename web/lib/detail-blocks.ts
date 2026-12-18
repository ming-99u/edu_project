/**
 * 상세 페이지 인터랙티브 칸의 재료 — 함정·기준 변경·자가진단·서류 체크리스트.
 *
 * DB 는 programs.pitfalls / year_changes / self_check_items / checklist_docs (migration 022) 에 담고,
 * 아직 채우지 않은 63개 글은 **있는 데이터로만** 보조한다 (없는 사실을 만들지 않는다):
 *
 *   함정      programs.pitfalls → guide.mistakes (2차 가공이 쓴 "이런 점을 많이 놓쳐요")
 *   기준 변경  programs.year_changes → guide.year_changes
 *   자가진단   self_check_items → guide.checklist (예/아니오 질문) → target bullet
 *   서류      checklist_docs → guide.documents → 원문(대상·요약)에 적힌 교직원 서류 이름
 *
 * 이 파일은 DB·Next 를 모르는 순수 함수만 둔다 (node 테스트가 typescript 로 그대로 돌린다).
 */

export interface Pitfall {
  title: string;
  /** 비어 있으면 제목 한 줄로만 보여 준다 */
  detail: string;
}

export interface YearChange {
  item: string;
  before: string;
  after: string;
  note?: string;
}

export interface SelfCheckItem {
  question: string;
  hint?: string;
}

export interface DetailBlocks {
  /** 자주 막히는 함정 · 탈락 사유 (최대 3) */
  pitfalls: Pitfall[];
  /** pitfalls 를 어디서 가져왔는지 — 화면 문구(출처 안내)에 쓴다 */
  pitfallsSource: "db" | "guide" | "none";
  /** 전년 대비 바뀐 기준 (최대 5) */
  yearChanges: YearChange[];
  /** 내 조건 자가진단 문항 (최대 6) */
  selfChecks: SelfCheckItem[];
  /** 문항의 관계 — all: 모두 해당 / any: 이 중 하나 */
  selfCheckMode: "all" | "any";
  /** 서류 준비 체크리스트 (최대 12) */
  docs: string[];
  docsSource: "db" | "guide" | "text" | "none";
}

const LIMITS = { pitfalls: 3, yearChanges: 5, selfChecks: 6, docs: 12 };
// 문자열 함정 한 줄의 표시 상한 — 예전에는 80자에서 잘라 “실제 마감은 12.23.(…”처럼 핵심 숫자가 사라졌다
// (2026-12-18). quality 의 mistakes 한 항목 상한(250자)과 같은 값으로 두고, 길이 규칙(80자 이내)은
// AI 지침·검증 경고가 맡는다. 여기서는 있던 문장을 잘라 버리지 않는다.
const PITFALL_TEXT_MAX = 250;

/** 태그·엔티티를 걷어내고 한 줄로. 길면 자른다 (문장이 끊기면 … 를 붙인다) */
function line(raw: unknown, max: number): string {
  if (typeof raw !== "string") return "";
  const text = raw
    .replace(/<[^>]*>/g, " ")
    .replace(/&nbsp;/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/[ \t]+/g, " ")
    .replace(/\s*\n+\s*/g, " ")
    .trim();
  if (!text) return "";
  return text.length > max ? `${text.slice(0, max - 1).trim()}…` : text;
}

const asArray = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);

// ── 함정 ────────────────────────────────────────────────────

/**
 * 함정 목록. DB(pitfalls)는 규격상 3개까지지만, guide.mistakes 를 대신 보여 줄 때는 이미 실린 5개를
 * 잘라 버리지 않는다 (있던 내용을 숨기는 셈이 된다) — limit 으로 받는다.
 */
export function parsePitfalls(raw: unknown, limit = LIMITS.pitfalls): Pitfall[] {
  const out: (Pitfall | null)[] = asArray(raw).map((x) => {
    if (typeof x === "string") {
      const title = line(x, PITFALL_TEXT_MAX);
      return title ? { title, detail: "" } : null;
    }
    if (!x || typeof x !== "object") return null;
    const o = x as Record<string, unknown>;
    const title = line(o.title ?? o.name ?? o.reason, 80);
    const detail = line(o.detail ?? o.body ?? o.how, 220);
    if (title) return { title, detail };
    return detail ? { title: line(detail, PITFALL_TEXT_MAX), detail: "" } : null;
  });
  return out.filter((p): p is Pitfall => !!p).slice(0, limit);
}

// ── 전년 대비 바뀐 기준 ──────────────────────────────────────

export function parseYearChanges(raw: unknown): YearChange[] {
  const out: (YearChange | null)[] = asArray(raw).map((x) => {
    if (typeof x === "string") {
      const item = line(x, 120);
      return item ? { item, before: "", after: "" } : null;
    }
    if (!x || typeof x !== "object") return null;
    const o = x as Record<string, unknown>;
    const item = line(o.item ?? o.title ?? o.name, 40);
    const before = line(o.before ?? o.prev ?? o.previous, 80);
    const after = line(o.after ?? o.now ?? o.current, 80);
    const note = line(o.note ?? o.aside, 200) || undefined;
    if (!item) return null;
    // 항목만 있고 무엇이 바뀌었는지가 없으면 화면에 보여 줄 게 없다
    if (!before && !after && !note) return null;
    return { item, before, after, ...(note ? { note } : {}) };
  });
  return out.filter((c): c is YearChange => !!c).slice(0, LIMITS.yearChanges);
}

// ── 자가진단 문항 ───────────────────────────────────────────

export function parseSelfChecks(raw: unknown): SelfCheckItem[] {
  const out: (SelfCheckItem | null)[] = asArray(raw).map((x) => {
    if (typeof x === "string") {
      const question = line(x, 150);
      return question ? { question } : null;
    }
    if (!x || typeof x !== "object") return null;
    const o = x as Record<string, unknown>;
    const question = line(o.question ?? o.q ?? o.text ?? o.item, 150);
    const hint = line(o.hint ?? o.note, 120) || undefined;
    return question ? { question, ...(hint ? { hint } : {}) } : null;
  });
  return out.filter((s): s is SelfCheckItem => !!s).slice(0, LIMITS.selfChecks);
}

// ── 서류 ────────────────────────────────────────────────────

export function parseDocs(raw: unknown): string[] {
  const out = asArray(raw)
    .map((x) => {
      if (typeof x === "string") return line(x, 120);
      if (x && typeof x === "object") {
        const o = x as Record<string, unknown>;
        return line(o.name ?? o.doc ?? o.title, 120);
      }
      return "";
    })
    .filter(Boolean);
  return [...new Set(out)].slice(0, LIMITS.docs);
}

/** 원문(대상·요약)에 실제로 적힌 서류 이름만 골라 낸다 — 짐작으로 "신분증" 같은 말을 붙이지 않는다 */
const DOC_WORDS: { re: RegExp; label: string }[] = [
  { re: /재직증명서/, label: "재직증명서" },
  { re: /경력증명서/, label: "경력증명서" },
  { re: /신분증/, label: "신분증" },
  { re: /통장\s*사본|예금\s*계좌/, label: "통장 사본" },
  { re: /신청서/, label: "신청서" },
  { re: /복무\s*상황부/, label: "복무상황부" },
  { re: /진단서/, label: "진단서" },
  { re: /가족관계증명서/, label: "가족관계증명서" },
  { re: /주민등록등본/, label: "주민등록등본" },
  { re: /주민등록초본/, label: "주민등록초본" },
  { re: /건강\s*보험\s*납부\s*확인서/, label: "건강보험 납부확인서" },
  { re: /연수\s*이수증|수료증/, label: "연수 이수증" },
  { re: /자격증\s*사본/, label: "자격증 사본" },
  { re: /임용\s*관련\s*서류/, label: "임용 관련 서류" },
  { re: /붙임\s*\d/, label: "붙임 서식" },
];

export function extractDocHints(text: string | null | undefined, limit = LIMITS.docs): string[] {
  const body = typeof text === "string" ? text : "";
  if (!body) return [];
  const found = DOC_WORDS.filter((w) => w.re.test(body)).map((w) => w.label);
  return [...new Set(found)].slice(0, limit);
}

// ── 대상 문장·체크리스트 → 예/아니오 문항 ─────────────────────

const BULLET = /^\s*(?:[-•▪◦·*]|\d+[.)]|[①-⑳])\s*/;

/**
 * target bullet → 자가진단 항목.
 * 문장을 **그대로** 쓴다 — 끝을 "인가요?" 로 바꾸면 "…이어야 합니다인가요?" 처럼 말이 깨지고,
 * 원문을 다듬다 사실을 바꿀 위험도 있다. 화면은 항목마다 예/아니오만 받으므로 문장이어도 답할 수 있다.
 */
export function selfChecksFromTarget(target: string | null | undefined, limit = LIMITS.selfChecks): SelfCheckItem[] {
  if (!target) return [];
  // "…해요. …해요." 가 한 줄로 붙어 오면 문장 단위로 끊는다 (뷰포트 폭이 아니라 문장이 기준)
  const lines = target
    .split(/\n+/)
    .flatMap((l) => l.split(/다\.\s+/).map((s, i, arr) => (i < arr.length - 1 ? `${s}다.` : s)))
    .map((s) => s.replace(BULLET, "").replace(/[.。]\s*$/, "").trim())
    .filter((s) => s.length >= 4 && s.length <= 120);
  // 원문에 태그·엔티티가 섞여 있어도 화면에 그대로 나가지 않게 한 번 더 정리한다
  return [...new Set(lines.map((l) => line(l, 120)).filter(Boolean))].slice(0, limit).map((question) => ({ question }));
}

// ── 판정 ────────────────────────────────────────────────────

export type SelfCheckAnswer = "yes" | "no" | null;
export type SelfCheckLevel = "high" | "check" | "low";

export interface SelfCheckVerdict {
  level: SelfCheckLevel;
  /** 결과 제목 — 신청 가능성 높음 / 일부 조건 확인 필요 / 대상 외 가능성 */
  title: string;
  /** 이유 한두 문장 */
  detail: string;
  /** 아니오로 답한 문항 (이유 목록에 그대로 보여 준다) */
  missed: number[];
}

const LEVEL_TITLE: Record<SelfCheckLevel, string> = {
  high: "신청 가능성 높음",
  check: "일부 조건 확인 필요",
  low: "대상 외 가능성",
};

/**
 * 답한 것만으로 판정한다 (빈칸은 세지 않는다).
 *  - all: 모두 "예"면 높음 · "아니오"가 섞이면 확인 필요 · 전부 "아니오"면 대상 외 가능성
 *  - any: 하나라도 "예"면 높음 · 모두 "아니오"면 대상 외 가능성 · 아직 모르면 확인 필요
 */
export function verdictFor(
  answers: readonly SelfCheckAnswer[],
  mode: "all" | "any" = "all"
): SelfCheckVerdict | null {
  const total = answers.length;
  if (!total) return null;
  const missed = answers.reduce<number[]>((acc, a, i) => (a === "no" ? [...acc, i] : acc), []);
  const yes = answers.filter((a) => a === "yes").length;
  const answered = answers.filter((a) => a !== null).length;
  if (!answered) return null;

  let level: SelfCheckLevel;
  if (mode === "any") {
    level = yes > 0 ? "high" : answered === total ? "low" : "check";
  } else if (yes === 0) {
    level = "low";
  } else if (missed.length === 0 && answered === total) {
    level = "high";
  } else {
    level = "check";
  }

  const remaining = total - answered;
  const detail =
    level === "high"
      ? mode === "any"
        ? "해당되는 조건이 있어요. 공고의 신청 기간과 서류를 확인하고 신청해 보세요."
        : "적어 주신 조건이 모두 맞아요. 공고의 신청 기간과 서류를 확인하고 신청해 보세요."
      : level === "low"
        ? "답한 조건이 공고의 대상과 맞지 않아요. 비슷한 다른 지원사업을 함께 살펴보세요."
        : remaining > 0 && missed.length === 0
          ? `남은 ${remaining}개 항목까지 답하면 판정이 끝나요.`
          : "답한 항목 중 맞지 않는 조건이 있어요. 아래 내용을 확인해 보세요.";

  return { level, title: LEVEL_TITLE[level], detail, missed };
}

// ── 화면용 묶음 ─────────────────────────────────────────────

export interface GuideLike {
  checklist?: string[];
  checklistMode?: "all" | "any";
  documents?: string[];
  mistakes?: string[];
  /** guide jsonb 에 함께 담아 둔 경우 (컬럼이 없는 DB·옛 글) */
  pitfalls?: unknown;
  year_changes?: unknown;
  self_check_items?: unknown;
  checklist_docs?: unknown;
}

export interface DetailSource {
  pitfalls?: unknown;
  year_changes?: unknown;
  self_check_items?: unknown;
  checklist_docs?: unknown;
  target?: string | null;
  summary?: string | null;
}

export function resolveDetailBlocks(row: DetailSource, guide?: GuideLike | null): DetailBlocks {
  const dbPitfalls = parsePitfalls(row.pitfalls);
  // guide.mistakes 는 최대 5개까지 실려 있다 — 대신 보여 줄 때는 그대로 다 보여 준다
  const guidePitfalls = parsePitfalls(guide?.pitfalls).length
    ? parsePitfalls(guide?.pitfalls)
    : parsePitfalls(guide?.mistakes, 5);
  const pitfalls = dbPitfalls.length > 0 ? dbPitfalls : guidePitfalls;
  const pitfallsSource: DetailBlocks["pitfallsSource"] =
    dbPitfalls.length > 0 ? "db" : pitfalls.length > 0 ? "guide" : "none";

  const yearChanges = parseYearChanges(row.year_changes).length
    ? parseYearChanges(row.year_changes)
    : parseYearChanges(guide?.year_changes);

  // 교직원 자료(지침·운영계획)에는 복지형 elig_* 요건(무주택·임신·다자녀…)이 거의 없다 —
  // 그 자가진단은 2026-11-30 에 걷고, 원문의 대상 문장과 guide.checklist 만 쓴다.
  const dbSelfChecks = parseSelfChecks(row.self_check_items);
  const guideSelfChecks = parseSelfChecks(guide?.checklist);
  const targetSelfChecks = selfChecksFromTarget(row.target);
  const selfChecks = dbSelfChecks.length
    ? dbSelfChecks
    : guideSelfChecks.length >= 2
      ? guideSelfChecks
      : targetSelfChecks.length >= 2
        ? targetSelfChecks
        : [];
  // guide.checklist 는 "이 중 하나(any)" 사업에서도 문항 자체는 그대로 쓴다
  const selfCheckMode: "all" | "any" =
    !dbSelfChecks.length && guideSelfChecks.length >= 2 && guide?.checklistMode === "any" ? "any" : "all";

  const dbDocs = parseDocs(row.checklist_docs);
  const guideDocs = parseDocs(guide?.documents);
  const textDocs = extractDocHints([row.target, row.summary].filter(Boolean).join(" "));
  const docs = dbDocs.length ? dbDocs : guideDocs.length ? guideDocs : textDocs;
  const docsSource: DetailBlocks["docsSource"] = dbDocs.length
    ? "db"
    : guideDocs.length
      ? "guide"
      : textDocs.length
        ? "text"
        : "none";

  return { pitfalls, pitfallsSource, yearChanges, selfChecks, selfCheckMode, docs, docsSource };
}
