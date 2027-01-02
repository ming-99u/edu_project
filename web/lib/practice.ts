/**
 * 상세 페이지의 **실무 체크포인트** — programs.guide.practice 를 화면에 쓸 모양으로 거른다.
 *
 * 교직원이 자료를 열었을 때 막히는 지점은 내용이 아니라 절차다(결재선·제출처·서류·시기·시스템).
 * 파이프라인(refine.build_practice)이 원문 첨부에서 뽑아 둔 값만 받고, 여기서 한 번 더 모양을 본다.
 *
 * 지키는 것
 *  - 원문에 없는 절차·서류·메뉴 경로를 화면이 만들어 내지 않는다 — 빈 칸은 그리지 않는다.
 *  - 근거(basis) 없는 값은 보여 주지 않는다. 화면 아래 "근거 보기"가 이 사이트의 공신력이다.
 *  - confidence 가 none 이면 블록 자체를 그리지 않는다(스캔 PDF 처럼 글자가 안 뽑힌 문서).
 *
 * 이 파일은 import 가 없다(tests/practice.test.cjs 가 그대로 실행한다).
 */

export type ApprovalPath = "school" | "office" | "system" | "mixed" | "unknown";

export interface PracticeStep {
  n: number;
  /** 누가 — 신청자 · 행정실 · 학교장 · 교육청 (원문에 없으면 빈 문자열) */
  actor: string;
  /** 무엇을 */
  action: string;
  /** 어느 시스템에서 (원문에 없으면 빈 문자열) */
  system: string;
  note: string;
}

export interface PracticeDoc {
  name: string;
  /** 붙임·서식 번호 (예: "붙임3") */
  form: string;
  /** 항상 | 해당 시 | 지급 후 */
  when: string;
}

export interface PracticeSeason {
  vacation: string;
  semesterStart: string;
  note: string;
}

export interface PracticeSystem {
  system: string;
  /** 원문에 적힌 메뉴 경로 — "복무 > 휴가신청" */
  path: string;
  note: string;
}

export interface PracticeBasis {
  /** 원문 문장 그대로 (요약 아님, 200자 이내) */
  quote: string;
  /** 어느 첨부의 어느 부분인지 */
  from: string;
}

export interface ProgramPractice {
  approvalPath: ApprovalPath;
  approvalNote: string;
  steps: PracticeStep[];
  docs: PracticeDoc[];
  season: PracticeSeason | null;
  systems: PracticeSystem[];
  basis: PracticeBasis[];
  confidence: "high" | "low";
}

/** 결재선 배지 문구 — approvalPath 를 사람이 읽는 말로 */
export const APPROVAL_LABEL: Record<ApprovalPath, string> = {
  school: "기관 안에서 결재해요",
  office: "교육청으로 올라가요",
  system: "시스템에서 직접",
  mixed: "학교 결재 + 교육청 제출",
  unknown: "절차 확인 필요",
};

// docs 상한 16 — 2027-01-02: 8개 상한이 채용 공고(pen_job:1188319)의 최종합격자 제출서류 7종을 잘라
// 화면에서 사라졌다. 파이프라인 refine.PRACTICE_DOCS_MAX 와 같은 값이다.
const LIMITS = { steps: 8, docs: 16, systems: 3, basis: 3, action: 120, note: 200, quote: 200 };

const APPROVAL_PATHS: ApprovalPath[] = ["school", "office", "system", "mixed", "unknown"];

/** 태그·엔티티를 걷어내고 한 줄로. 길면 자른다 */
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

const arr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const obj = (v: unknown): Record<string, unknown> => (v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : {});

function parseSteps(raw: unknown): PracticeStep[] {
  const out: (PracticeStep | null)[] = arr(raw).map((x, i) => {
    if (typeof x === "string") {
      const action = line(x, LIMITS.action);
      return action ? { n: i + 1, actor: "", action, system: "", note: "" } : null;
    }
    const o = obj(x);
    const action = line(o.action ?? o.text ?? o.step, LIMITS.action);
    if (!action) return null;
    const n = typeof o.n === "number" && Number.isFinite(o.n) && o.n > 0 ? Math.floor(o.n) : i + 1;
    return {
      n,
      actor: line(o.actor, 20),
      action,
      system: line(o.system, 20),
      note: line(o.note, LIMITS.note),
    };
  });
  return out.filter((s): s is PracticeStep => !!s).slice(0, LIMITS.steps);
}

function parseDocs(raw: unknown): PracticeDoc[] {
  const out: (PracticeDoc | null)[] = arr(raw).map((x) => {
    if (typeof x === "string") {
      const tidied = tidyDocName(line(x, 80), "");
      return tidied.name ? { name: tidied.name, form: tidied.form, when: "" } : null;
    }
    const o = obj(x);
    const tidied = tidyDocName(line(o.name ?? o.doc ?? o.title, 80), line(o.form, 20));
    if (!tidied.name) return null;
    return { name: tidied.name, form: tidied.form, when: line(o.when, 12) };
  });
  return out.filter((d): d is PracticeDoc => !!d).slice(0, LIMITS.docs);
}

/** 붙임·서식 번호 — `붙임 1-4`, `[붙임2]`, `서식 3`, `별지 제1호 서식` */
const DOC_FORM_NO = /(?:\[\s*)?(?:붙임\s*\d+(?:\s*-\s*\d+)?|서식\s*\d+|별지\s*제?\s*\d+\s*호?\s*서식)(?:\s*\])?/;

/**
 * 서류 이름·서식 번호를 화면에 쓰기 좋게 나눈다 (2026-12-14).
 *
 * 원문 표·목록에서 이름과 번호가 붙어 나오는 경우가 있다 — `채용서류 반환청구서붙임 1-4`,
 * `1.응시원서`, `[붙임2]자기소개서`. 그대로 그리면 화면에서 이름과 배지가 한 단어처럼 붙어 읽힌다.
 * 이름 안에 섞인 번호는 떼어 `form` 으로 옮기고, 앞에 붙은 번호(1. · ①)는 지운다.
 */
export function tidyDocName(rawName: string, rawForm: string): { name: string; form: string } {
  let name = (rawName ?? "").trim();
  let form = (rawForm ?? "").trim();
  if (!name) return { name: "", form: form.replace(/[\[\]]/g, "").trim() };

  // 이름 앞의 줄번호·원문자 번호 — "1.응시원서", "① 신청서"
  name = name.replace(/^(?:\d{1,2}\s*[.)]|[\u2460-\u2473])\s*/, "").trim();

  const inName = name.match(DOC_FORM_NO);
  if (inName && inName.index !== undefined) {
    const rest = `${name.slice(0, inName.index)} ${name.slice(inName.index + inName[0].length)}`
      .replace(/\s+/g, " ")
      .trim()
      .replace(/^[\-·,:]+|[\-·,:]+$/g, "")
      .trim();
    if (rest.length >= 2) {
      name = rest;
      if (!form) form = inName[0].replace(/[\[\]]/g, "").trim();
    }
  }
  return { name, form: form.replace(/[\[\]]/g, "").trim() };
}

function parseSeason(raw: unknown): PracticeSeason | null {
  const o = obj(raw);
  const vacation = line(o.vacation, 20);
  const semesterStart = line(o.semesterStart ?? o.semester_start, 20);
  const note = line(o.note, LIMITS.note);
  if (!vacation && !semesterStart && !note) return null;
  return { vacation, semesterStart, note };
}

function parseSystems(raw: unknown): PracticeSystem[] {
  const out: (PracticeSystem | null)[] = arr(raw).map((x) => {
    const o = obj(x);
    const system = line(o.system, 20);
    // 메뉴 경로가 원문에 없으면 "시스템"만 남기지 않는다 — 추측한 경로처럼 읽힌다
    const path = line(o.path, 80);
    const note = line(o.note, LIMITS.note);
    if (!system || (!path && !note)) return null;
    return { system, path, note };
  });
  return out.filter((s): s is PracticeSystem => !!s).slice(0, LIMITS.systems);
}

function parseBasis(raw: unknown): PracticeBasis[] {
  const out: (PracticeBasis | null)[] = arr(raw).map((x) => {
    const o = obj(x);
    const quote = line(o.quote, LIMITS.quote);
    if (!quote) return null;
    return { quote, from: line(o.from, 80) };
  });
  return out.filter((b): b is PracticeBasis => !!b).slice(0, LIMITS.basis);
}

/**
 * 화면 카드로 보여 줄 만한 내용이 있는가 — 「NEIS > 기본」 한 줄만 남는 경우는 얇다고 본다.
 *
 * 2026-12-04: 부산 유연근무제 지침에서 제목 + 경고문 + `NEIS > 기본` 한 줄만 떠서, 대표 차별 기능이
 * "덜 만든 기능"처럼 보였다. 절차·서류·시기·결재선 안내 중 하나라도 있으면 충분하고,
 * 시스템 경로만 있으면 메뉴 깊이(2단계 이상)나 설명이 있는 것만 내용으로 친다.
 */
export function isThinPractice(p: ProgramPractice): boolean {
  if (p.approvalNote || p.steps.length || p.docs.length || p.season) return false;
  return !p.systems.some((s) => !!s.note || s.path.split(">").map((v) => v.trim()).filter(Boolean).length >= 2);
}

/**
 * guide.practice → 화면용. 그릴 것이 없거나 confidence 가 none 이면 null.
 * 화면이 블록을 숨기는 판단은 이 함수 하나로 끝낸다.
 */
export function parsePractice(raw: unknown): ProgramPractice | null {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const g = raw as Record<string, unknown>;
  // high 만 근거가 충분하다는 뜻이고, none 만 블록을 숨긴다. 그 밖의 값(옛 데이터·오타)은 low 로 보되
  //   "원문에 일부만 적혀 있어요" 안내를 달아 확인을 권한다 — 모르는 값을 none 으로 삼켜 카드를 통째로 숨기지 않는다.
  const confidence: "high" | "low" = g.confidence === "high" ? "high" : "low";
  if (g.confidence === "none") return null;

  const rawPath = typeof g.approvalPath === "string" ? (g.approvalPath as ApprovalPath) : "unknown";
  const approvalPath: ApprovalPath = APPROVAL_PATHS.includes(rawPath) ? rawPath : "unknown";
  const approvalNote = line(g.approvalNote, LIMITS.note);
  const steps = parseSteps(g.steps);
  const docs = parseDocs(g.docs);
  const season = parseSeason(g.season);
  const systems = parseSystems(g.neis ?? g.systems);
  const basis = parseBasis(g.basis);

  // 절차를 하나도 못 보여 주면 이 블록은 빈 껍데기다 — 근거만 있는 카드는 그리지 않는다
  if (!approvalNote && !steps.length && !docs.length && !season && !systems.length) return null;

  return {
    approvalPath: approvalNote || steps.length ? approvalPath : "unknown",
    approvalNote,
    steps,
    docs,
    season,
    systems,
    basis,
    confidence,
  };
}
