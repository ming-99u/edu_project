/**
 * 검색 결과에 보이는 title·description 규칙 — 한 곳에서 정한다.
 *
 * title
 *  - 상세: "{자료명} 대상·기간·서류 (2026)"  (레이아웃 template 이 " | 교원모아" 를 붙인다)
 *    꼬리표는 글 유형(lib/doc-type.ts)을 따른다 — 공고형만 "대상·기간·지원내용/준비서류" 이고
 *    자료형(지침·매뉴얼)은 "개정 내용·적용 기준", 서삭형은 "서식·작성요령".
 *    사업명에 이미 연도가 있으면 "(2026)" 은 붙이지 않는다.
 *    교육·서비스·공간처럼 돈을 주는 사업이 아니면 "금액" 대신 "내용" (benefit_type 으로 판단).
 *
 * description
 *  - 120~150자, 항상 완결된 문장으로 끝난다. 글자 수에 맞춰 문장 중간을 자르지 않는다.
 *  - 2차 가공 요약이 있으면 그 문장으로 시작하고, 지역·분야·금액·신청 기간 문장을 붙여 길이를 채운다.
 *  - 원문(정부 공고) 필드는 여러 줄·기호가 섞여 있어 짧고 깔끔할 때만 문장에 넣는다.
 */
import { plainText } from "./site";
import { normalizeSido } from "./regions";
import { docKind, type DocKind } from "./doc-type";

/** 글 제목에 붙는 기준 연도 — 법정 수치가 바뀌면 함께 올린다 */
export const CALC_BASE_YEAR = 2026;

export const DESC_MIN = 120;
export const DESC_MAX = 150;

const CATEGORY_LABEL: Record<string, string> = {};

/** 마지막 한글 글자에 받침이 있는지 — 없으면 null (영문·숫자로 끝남) */
function hasBatchim(word: string): boolean | null {
  const core = word.replace(/\s*[(（[][^)）\]]*[)）\]]\s*$/, "").trim(); // 끝 괄호 묶음은 건너뛴다
  const ch = core.match(/[가-힣](?=[^가-힣]*$)/)?.[0];
  if (!ch || !/[가-힣]$/.test(core)) return null;
  return (ch.charCodeAt(0) - 0xac00) % 28 !== 0;
}

/** 은/는, 이에요/예요 같은 조사 선택 */
export function josa(word: string, withBatchim: string, without: string): string {
  const b = hasBatchim(word);
  return word + (b === null ? `${withBatchim}(${without})` : b ? withBatchim : without);
}

/** "이에요/예요" — 영문·숫자로 끝나면 "이에요" */
function ieyo(word: string): string {
  const b = hasBatchim(word);
  return word + (b === false ? "예요" : "이에요");
}

/** 평문을 문장 단위로 나눈다 (마침표·물음표·느낌표 뒤 공백 기준) */
export function sentences(text: string | null | undefined): string[] {
  const t = plainText(text);
  if (!t) return [];
  return t
    .split(/(?<=[.?!])\s+/)
    .map((s) => s.trim())
    .filter(Boolean)
    .map((s) => (/[.?!]$/.test(s) ? s : `${s}.`));
}

/** 원문 필드가 문장에 넣을 만큼 짧고 깔끔한지 — 첫 줄만, 기호·안내 문구 없이 */
function cleanShort(raw: string | null | undefined, max: number): string | null {
  const first = (raw ?? "").split("\n")[0];
  const t = plainText(first).replace(/[.。]+$/, "");
  if (!t || t.length > max) return null;
  if (/[※①②③④⑤•\[\]]|홈페이지|공고문|참조|확인/.test(t)) return null;
  return t;
}

/** "2026-11-02 ~ 2026-11-20 18:00" → "2026-11-02", "2026-11-20" */
function deadlineSentence(raw: string | null | undefined): string | null {
  const t = plainText(raw);
  if (!t) return null;
  if (/상시|수시/.test(t)) return "상시 신청할 수 있어요.";
  const dates = t.match(/\d{4}[-.]\d{1,2}[-.]\d{1,2}/g);
  if (!dates) return null;
  if (dates.length >= 2) return `신청 기간은 ${dates[0]}부터 ${dates[1]}까지예요.`;
  return `${dates[0]}까지 신청할 수 있어요.`;
}

export interface DescInput {
  name: string;
  summary?: string | null;
  category?: string | null;
  region?: string | null;
  district?: string | null;
  amount?: string | null;
  deadline?: string | null;
}

/** 지역 표기 — "경남 의령군", "전국". 시·도로 알아볼 수 없는 값이면 null (원문 오류 방어) */
export function areaLabel(region?: string | null, district?: string | null): string | null {
  const r = (region ?? "").trim();
  if (!r || r === "전국") return "전국";
  const sido = normalizeSido(r);
  if (!sido || sido === "전국") return null;
  const d = (district ?? "").trim();
  return /^[가-힣]+(시|군|구)$/.test(d) ? `${sido} ${d}` : sido;
}

/**
 * 120~150자 완결 문장 description.
 * 문장을 순서대로 붙이되 DESC_MAX 를 넘기는 문장은 건너뛰고, DESC_MIN 을 넘으면 거기서 멈춘다.
 * 모든 문장을 붙여도 짧으면 짧은 대로 둔다 (잘린 문장보다 짧은 완결 문장이 낫다).
 */
export function programDescription(p: DescInput): string {
  const name = plainText(p.name);
  const area = areaLabel(p.region, p.district);
  const cat = p.category ? CATEGORY_LABEL[p.category] ?? p.category : "";
  const kind = cat ? `${cat} 자료` : "교직원 복지 자료";
  const where = area === "전국" ? "전국 공통 " : area ? `${area}교육청의 ` : "";

  const summary = sentences(p.summary).filter((s) => s.length <= DESC_MAX);
  // 2차 가공된 금액은 이미 해요체 문장이다 → 첫 문장을 그대로. 원문 금액은 짧은 명사구일 때만 틀에 넣는다.
  const amountSentence = /(어요|아요|해요|예요|에요|돼요|줘요|니다)\.?(\s|$)/.test(plainText(p.amount))
    ? sentences(p.amount)[0]
    : (() => {
        const a = cleanShort(p.amount, 45);
        return a ? `지원 내용은 ${ieyo(a)}.` : null;
      })();

  const candidates = [
    ...summary,
    summary.length ? (where ? `${where}${kind}이에요.` : null) : `${josa(name, "은", "는")} ${where}${kind}이에요.`,
    amountSentence && amountSentence.length <= 80 ? amountSentence : null,
    deadlineSentence(p.deadline),
    "대상과 기간, 준비서류를 원문에서 확인해 정리했어요.",
    "신청 전 교육청 원문과 첨부 지침을 꼭 다시 확인해 주세요.",
  ].filter((s): s is string => !!s);

  let out = "";
  for (const s of candidates) {
    const next = out ? `${out} ${s}` : s;
    if (next.length > DESC_MAX) continue;
    out = next;
    if (out.length >= DESC_MIN) break;
  }
  return out;
}

/**
 * 분야·시도 허브 title/description — 페이지마다 다른 숫자(건수·분야 구성·마감 임박)로 채워 중복 설명을 피한다.
 * title: "{이름} 지원금·지원사업 {연도} — 모집 중 N건"
 */
export function hubTitle(name: string, count: number | null, year = currentYearKst()): string {
  return count && count > 0 ? `${name} 교직원 복지 자료 ${year} — ${count}건` : `${name} 교직원 복지 자료 ${year}`;
}

export function hubDescription(opts: {
  name: string;
  count: number | null;
  /** 분야별 건수 — 많은 순으로 2~3개를 문장에 넣는다 */
  byCategory?: Record<string, number>;
  /** 7일 안에 마감하는 건수 */
  closingSoon?: number;
  /** 교육청 허브면 전국 공통 건수 */
  districts?: number;
  intro?: string;
}): string {
  const { name, count, byCategory = {}, closingSoon, districts, intro } = opts;
  const top = Object.entries(byCategory)
    .filter(([, n]) => n > 0)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)
    .map(([c, n]) => `${CATEGORY_LABEL[c] ?? c} ${n}건`);
  const candidates = [
    count && count > 0
      ? `${name}에서 볼 수 있는 교직원 복지·복무 자료 ${count}건을 모았어요.`
      : intro ?? `${name} 교직원 복지·복무 자료를 한곳에 모았어요.`,
    top.length ? `분야별로는 ${top.join("·")}이에요.` : null,
    closingSoon ? `${closingSoon}건은 7일 안에 신청이 끝나요.` : null,
    districts ? `전국 공통 자료 ${districts}건도 함께 볼 수 있어요.` : null,
    "대상과 기간, 준비서류를 원문 기준으로 정리하고, 교육청 원문과 첨부 지침을 함께 확인할 수 있게 했어요.",
  ].filter((s): s is string => !!s);
  let out = "";
  for (const s of candidates) {
    const next = out ? `${out} ${s}` : s;
    if (next.length > DESC_MAX) continue;
    out = next;
    if (out.length >= DESC_MIN) break;
  }
  return out;
}

/** 상세 title — 레이아웃이 " | 교원모아" 를 붙인다 */
/** 현금성 지원인지 — 출처의 지원 유형 표기로 본다. 모르면 현금성으로 (기존 제목 유지) */
export function isCashBenefit(benefitType?: string | null): boolean {
  const t = (benefitType ?? "").trim();
  if (!t) return true;
  if (/현금|지급|바우처|이용권|카드|상품권|대출|이자|융자|보조금|지원금|장려금|수당|급여/.test(t)) return true;
  if (/프로그램|서비스|교육|상담|시설|공간|보육|입주|컨설팅|멘토링|문화|체험|돌봄|의료|검진|사업화/.test(t)) return false;
  return true;
}

// 한 줄 요약 제목(guide.headline)이 이미 기간·금액을 담고 있으면 꼬리표를 붙이지 않는다 (2026-12-18).
//   1186747 “대동중 … — 2027.3.1.~2028.2.29., 12.22. 16:00 마감” + “대상·기간·지원내용” = 82자 —
//   같은 말이 두 번 나오고 검색 결과(60자 안팎)에서 뒤가 잘린다. “2026년” 같은 연도만 있는
//   자료형 제목은 그대로 꼬리표를 붙인다.
// 2026-12-19: '월 57시간 범위'·'3개월 안에 써야' 처럼 기간·시간 표지가 있는 제목도 꼬리표를 붙이지 않는다
//   (jje_hr 1302089·1310108 — 70자가 넘어 뒤가 잘렸다).
const HAS_OWN_PERIOD = /\d{1,2}\s*[.\/]\s*\d{1,2}/;
const HAS_OWN_DURATION = /\d+\s*(?:시간|일|개월|주)/;
const HAS_OWN_AMOUNT = /\d[\d,]*(?:\.\d+)?\s*(?:원|만\s*원)/;

export function programTitle(
  name: string,
  checkedAt?: string | null,
  benefitType?: string | null,
  kind?: DocKind | null,
): string {
  const n = plainText(name);
  if (HAS_OWN_PERIOD.test(n) || HAS_OWN_DURATION.test(n) || HAS_OWN_AMOUNT.test(n)) return n;
  // 꼬리표는 글 유형마다 다르다 — 지침은 "언제까지 신청"하는 글이 아니고, 서식은 작성 요령이 핵심이다.
  //   공고형: 대상·기간·지원내용(현금성) / 대상·기간·준비서류 · 자료형: 개정 내용·적용 기준 · 서식형: 서식·작성요령
  const docType = kind ?? docKind(n);
  const tail =
    docType === "material"
      ? "개정 내용·적용 기준"
      : docType === "form"
        ? "서식·작성요령"
        : isCashBenefit(benefitType)
          ? "대상·기간·지원내용"
          : "대상·기간·준비서류";
  if (/20\d{2}/.test(n)) return `${n} ${tail}`;
  const y = checkedAt?.match(/^(20\d{2})/)?.[1] ?? String(currentYearKst());
  return `${n} ${tail} (${y})`;
}

/** 한국 시간 기준 올해 */
export function currentYearKst(now = new Date()): number {
  return new Date(now.getTime() + 9 * 3600 * 1000).getUTCFullYear();
}

/**
 * 고정 문구 description 을 완결 문장 단위로 DESC_MAX 안에 맞춘다 (분야·계산기 소개문용).
 * 첫 문장이 이미 길면 그 문장만 쓴다.
 */
export function fitDescription(text: string): string {
  const parts = sentences(text);
  let out = "";
  for (const s of parts) {
    const next = out ? `${out} ${s}` : s;
    if (next.length > DESC_MAX) break;
    out = next;
  }
  return out || parts[0] || "";
}
