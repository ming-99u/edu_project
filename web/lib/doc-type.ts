/**
 * 문서형 자료(지침·운영계획·매뉴얼) 구분 — "일정 확인 필요"로 비어 보이는 문제를 없앤다.
 *
 * 교육청 게시판 자료는 두 종류다.
 *  · 공고·모집 — 신청 기간(마감일)이 있다.
 *  · 지침·운영계획·업무처리기준·매뉴얼 — 신청 기간이 없는 대신 적용 연도(기간)가 있다.
 *
 * 2026-12-04 이전에는 두 번째도 카드·상세에서 "신청 기간: 일정 확인 필요"로 나왔다. 교원모아 자료의
 * 거의 전부가 지침이라, 목록 카드마다 마감 칸이 비어 있는 것처럼 보였다(실제로는 26건 전부 마감일 없음).
 * 그래서 문서형은 '적용 기간'(제목의 연도)으로 보여 주고, 상세에서는 원문의 적용 기간을 확인하라고 안내한다.
 */

/** 문서형 제목에 흔히 붙는 말 — 공고가 아니라 안내·기준 문서다 */
const DOC_TITLE =
  /(지침|운영\s*계획|운영계획|업무\s*처리|업무처리|처리\s*기준|업무처리기준|매뉴얼|기준|규정|협약|가이드라인|해설|이행\s*계획|시행\s*계획|전보|교육자료|질의\s*응답|심의|회의\s*결과|회의결과)/;

/** 문서형 자료인가 — 제목으로 판단한다 (DB 에 문서 유형 칸이 없다) */
export function isGuideDoc(name: string | null | undefined): boolean {
  return DOC_TITLE.test(name ?? "");
}

/** 제목에 적힌 연도(2026년 …) — 적용 연도 표시에 쓴다 */
export function titleYear(name: string | null | undefined): number | null {
  const m = (name ?? "").match(/(20\d{2})/);
  return m ? Number(m[1]) : null;
}

/** 카드의 마감 칸에 쓸 문구 — 문서형은 '2026년 기준', 아니면 '일정 확인 필요' */
export function deadlineNote(name: string | null | undefined): string {
  if (!isGuideDoc(name)) return "일정 확인 필요";
  const year = titleYear(name);
  return year ? `${year}년 기준` : "상시 참고";
}

/** 상세의 기간 칸 이름 — 문서형은 '적용 기간' */
export function periodLabel(name: string | null | undefined): string {
  return isGuideDoc(name) ? "적용 기간" : "신청 기간";
}

/**
 * 상세의 기간 칸 값. 마감일을 못 읽었을 때(dl.text === "일정 확인 필요") 문서형이면
 * 비어 보이지 않게 적용 연도를 적고, 원문에서 기간을 확인하라고 덧붙인다.
 */
export function periodValue(name: string | null | undefined, dlText: string): string {
  if (dlText !== "일정 확인 필요") return dlText;
  if (!isGuideDoc(name)) return dlText;
  const year = titleYear(name);
  return year ? `${year}년 문서 · 원문에 적힌 적용 기간 확인` : "원문에 적힌 적용 기간 확인";
}
