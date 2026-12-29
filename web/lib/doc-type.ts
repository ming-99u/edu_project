/**
 * 글 유형(공고형 · 자료형 · 서식형) — "신청 기간이 없어 비어 보이는" 문제와 검색 제목을 함께 고친다.
 *
 * 교육청 게시판 자료는 세 종류다.
 *  · 공고형 — 신청 기간(마감일)이 있는 모집·신청 글.
 *  · 자료형 — 지침·운영계획·업무처리기준·단체협약 해설·내규·매뉴얼. 신청 기간 대신 적용 기간(연도)이 있고,
 *    상세의 기간 칸은 "신청 기간"이 아니라 "적용 기간"이어야 한다.
 *  · 서식형 — 신청서·양식·작성요령.
 *
 * 2026-12-04 이전에는 두 번째도 카드·상세에서 "신청 기간: 일정 확인 필요"로 나왔다. 교원모아 자료의
 * 거의 전부가 지침이라, 목록 카드마다 마감 칸이 비어 있는 것처럼 보였다(실제로는 26건 전부 마감일 없음).
 * 2026-12-05: 유형 이름을 파이프라인(refine.doc_kind → guide.doc_type)과 같은 값으로 맞췄다. 그래서
 * 화면은 제목 글자만 보지 않고 가공 결과의 판정을 먼저 믿는다 — 제목에 "지침"이 없어도 기준 문서일 수 있다.
 */

export type DocKind = "notice" | "material" | "form";

/** 자료형 제목 핵심 낱말 — '시행계획'을 뺀 목록 (파이프라인 refine.py _MATERIAL_CORE 와 같다) */
const DOC_TITLE_CORE =
  /(지침|운영\s*계획|운영계획|업무\s*처리|업무처리|처리\s*기준|업무처리기준|매뉴얼|편람|내규|규정|협약|가이드\s*라인|가이드라인|해설|이행\s*계획|전보|교육자료|질의\s*응답|심의|회의\s*결과|회의결과|지급\s*기준|산정\s*기준|업무\s*요령|연수\s*자료|합의서|운영\s*방안|운영방안)/;
/** 자료형 제목에 흔히 붙는 말 — 공고가 아니라 안내·기준 문서다 */
const DOC_TITLE = new RegExp(DOC_TITLE_CORE.source.replace(/\)$/, "|시행\\s*계획)"));
/** 채용 시험의 '시행계획'은 자료형 계획서가 아니라 공고다 (2026-12-29) */
const RECRUIT_EXAM_TITLE = /(채용|채용시험|필기시험|면접시험)/;

/**
 * 자료형 제목인가 — 제목에 채용·시험 낱말이 있고 자료형 단서가 '시행계획'뿐이면 공고형으로 둔다
 * (`…채용 … 면접시험 시행계획` → notice, `…전보시행 계획` → material).
 */
function isMaterialTitle(title: string): boolean {
  if (!DOC_TITLE.test(title)) return false;
  if (RECRUIT_EXAM_TITLE.test(title) && !DOC_TITLE_CORE.test(title)) return false;
  return true;
}

/**
 * "안내"는 자료형 제목에 흔하지만(`복무제도 안내`·`단체보험 청구 안내`) 공고형 제목에도 붙는다
 * (`채용 안내`·`신청 안내`·`지원사업 안내`). 그래서 DOC_TITLE 과 따로 두고, 공고형 낱말(NOTICE_TITLE)이
 * 없을 때만 자료형으로 본다 (2026-12-28 · 파이프라인 refine.py _ANNOUNCE_TITLE 과 같은 규칭).
 */
const ANNOUNCE_TITLE = /안내/;
/** 공고형 제목 낱말 — 파이프라인 refine.py _NOTICE_TITLE 과 같은 목록 */
const NOTICE_TITLE = /(모집|공모|접수|신청\s*안내|지원\s*사업|지원\s*계획|추천|선발|채용|공고)/;

/** 서식형 제목 — 파일을 받아 적는 자료다 */
const FORM_TITLE = /(서식|양식|작성\s*요령|신청서\s*모음|붙임\s*\d*\s*(?:서식|양식))/;

function isKind(value: unknown): value is DocKind {
  return value === "notice" || value === "material" || value === "form";
}

/**
 * 글 유형 — 가공 결과(guide.doc_type)가 있으면 그것을, 없으면 제목으로 판단한다.
 * 화면에서 쓰는 유일한 판정 창구다(카드·상세·검색 제목이 서로 다른 말을 하지 않게).
 */
export function docKind(name: string | null | undefined, fromGuide?: string | null): DocKind {
  if (isKind(fromGuide)) return fromGuide;
  const title = name ?? "";
  if (FORM_TITLE.test(title) && !isMaterialTitle(title)) return "form";
  if (isMaterialTitle(title)) return "material";
  // 2026-12-28: "안내" 도 자료형 — 단, 공고형 낱말이 함께 있는 `채용 안내`·`신청 안내` 는 공고형
  if (ANNOUNCE_TITLE.test(title) && !NOTICE_TITLE.test(title)) return "material";
  return "notice";
}

/** 자료형 자료인가 — 공고가 아니라 읽고 기준을 확인하는 문서 */
export function isGuideDoc(name: string | null | undefined, fromGuide?: string | null): boolean {
  return docKind(name, fromGuide) === "material";
}

/** 제목에 적힌 연도(2026년 …) — 적용 연도 표시에 쓴다 */
export function titleYear(name: string | null | undefined): number | null {
  const m = (name ?? "").match(/(20\d{2})/);
  return m ? Number(m[1]) : null;
}

/**
 * 연도를 못 읽은 자료형의 기간 문구 — 목록 카드와 상세가 **같은 말**을 쓴다.
 * 카드 "상시 참고" / 상세 "원문에 적힌 적용 기간 확인" 으로 갈려 있던 것을 하나로 모았다(2026-12-05).
 */
export const NO_PERIOD_TEXT = "원문에 적힌 적용 기간 확인";

/** 카드의 마감 칸에 쓸 문구 — 자료형·서식형은 '2026년 기준', 공고형은 '일정 확인 필요' */
export function deadlineNote(name: string | null | undefined, fromGuide?: string | null): string {
  if (docKind(name, fromGuide) === "notice") return "일정 확인 필요";
  const year = titleYear(name);
  return year ? `${year}년 기준` : NO_PERIOD_TEXT;
}

/** 상세의 기간 칸 이름 — 공고형만 '신청 기간', 나머지는 '적용 기간' */
export function periodLabel(name: string | null | undefined, fromGuide?: string | null): string {
  return docKind(name, fromGuide) === "notice" ? "신청 기간" : "적용 기간";
}

/** 파이프라인이 지침 본문에서 읽은 명시적 마감일 (guide.deadline) */
export interface GuideDeadline {
  /** YYYY-MM-DD */
  date: string;
  /** "청구 마감" 처럼 무엇의 마감인지 */
  label?: string;
  /** 원문 문장 (툴팁·근거용) */
  text?: string;
}

/**
 * 지침에 적힌 마감일을 사람이 읽는 말로 — "2026년 12월 15일 청구 마감".
 * 날짜 모양이 아니면 빈 문자열(화면은 이 값을 쓰지 않는다).
 */
export function guideDeadlineLabel(deadline?: GuideDeadline | null): string {
  const date = (deadline?.date ?? "").trim();
  const m = date.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!m) return "";
  const label = (deadline?.label ?? "").trim() || "마감";
  return `${+m[1]}년 ${+m[2]}월 ${+m[3]}일 ${label}`;
}

/**
 * 상세의 기간 칸 값.
 *
 * 1) 지침에 "청구 마감 2026. 12. 15." 처럼 명시적 마감일이 적혀 있으면 그것을 보여 준다 —
 *    예전에는 마감일을 못 읽어 "상시 신청 가능" 으로 뭉개져 청구 시기를 놓쳤다(2026-12-05).
 * 2) 날짜를 못 읽은 자료형이면 "상시 신청 가능" 대신 "2026년 기준" — 지침은 상시 신청하는 글이 아니다.
 * 3) 그 밖에는 원래 값 그대로.
 */
export function periodValue(
  name: string | null | undefined,
  dlText: string,
  options: { kind?: DocKind | null; fromGuide?: string | null; deadline?: GuideDeadline | null } = {},
): string {
  const kind = docKind(name, options.kind ?? options.fromGuide);
  const hasDates = /\d{1,2}월 \d{1,2}일/.test(dlText);
  if (!hasDates) {
    const deadline = guideDeadlineLabel(options.deadline);
    if (deadline) return deadline;
  }
  if (dlText !== "일정 확인 필요" && dlText !== "상시 신청 가능" && dlText !== "기간 확인") return dlText;
  if (kind === "notice") return dlText;
  const year = titleYear(name);
  return year ? `${year}년 기준` : NO_PERIOD_TEXT;
}
