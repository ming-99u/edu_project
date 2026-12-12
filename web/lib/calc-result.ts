/**
 * 계산기 **결과 요약** — 주소에 조건이 담긴 계산기 링크(`/calculator/welfare?office=경기&years=12`)를
 * 서버가 읽어 그 조건의 결과를 HTML 로 보여 주기 위한 글.
 *
 * 왜 필요한가 (2026-12-12 점검)
 *  계산은 브라우저에서만 해서 서버 HTML 은 **기본값(서울·0년 = 1,300점)** 이었다. 그런데 llms.txt 가
 *  "파라미터로 조건을 담아 바로 계산"이라 안내하니, AI·검색 스니펫은 경기·12년 링크를 열고도 서울
 *  1,300점을 인용했다(오답 인용). 그래서 조건이 붙은 요청은 서버가 직접 계산해 결과를 그린다.
 *
 * 지키는 것
 *  - 화면 계산기(lib/calc-welfare.ts)와 **같은 함수**로 계산한다 — 두 곳이 다른 숫자를 말하지 않게.
 *  - 확인하지 못한 교육청은 "참고값"이라고 밝힌다(사이트 전체 규칙).
 *  - 문장은 원문 근거가 있는 값만 쓴다 — 모르는 값(급여·개인 배정)은 만들지 않는다.
 *
 * 이 파일은 DB·Next 를 모르는 순수 함수다(tests/calc-result.test.cjs 가 그대로 실행한다).
 */
import {
  calcWelfare,
  formatPoints,
  formatWon,
  type WelfareInput,
  type WelfareOffice,
} from "./calc-welfare";

export interface CalcRow {
  label: string;
  value: string;
}

export interface CalcResultView {
  /** 한 문장 요약 — 본문 첫 문단·메타 설명에 그대로 쓴다 */
  headline: string;
  /** 입력한 조건 — 표로 보여 준다 */
  conditions: CalcRow[];
  /** 점수 계산 내역 */
  breakdown: CalcRow[];
  /** 근거·주의 한 줄 */
  note: string;
}

function points(value: number): string {
  return formatPoints(value);
}

/** 맞춤형복지 점수 계산기의 조건별 결과 요약 */
export function welfareResultView(input: WelfareInput, offices: WelfareOffice[]): CalcResultView {
  const result = calcWelfare(input, offices);
  const office = result.office;
  const year = office.year;

  const headline = `${office.office} 기준 ${year}년 예상 복지점수는 ${points(result.total)}(${formatWon(
    result.total,
  )})입니다.`;
  const unverified = office.verified
    ? ""
    : ` ${office.office}의 ${year}년 지침 배정표를 아직 확인하지 못해 국가 기준 구조로 계산한 참고값입니다. 정확한 배정 점수는 맞춤형복지포털에서 확인하세요.`;

  const conditions: CalcRow[] = [
    { label: "교육청", value: `${office.office}${office.verified ? "" : " (참고값)"}` },
    { label: "근속연수", value: `${input.serviceYears}년` },
    { label: "배우자", value: input.spouse ? "있음" : "없음" },
    { label: "직계존속 등 부양가족", value: `${input.dependents}명` },
    { label: "자녀", value: `${input.children}명` },
    {
      label: "발령 시기",
      value:
        input.hireMonth === null || input.hireMonth === undefined
          ? "올해 이전 발령"
          : `${year}년 ${input.hireMonth}월 발령 (월할 계산)`,
    },
  ];
  if (input.fixedTerm) {
    conditions.push({ label: "신분", value: `기간제·교육공무직 (계약 ${input.contractMonths || 12}개월)` });
  }
  conditions.push({ label: "건강검진(격년)", value: input.healthCheckup ? "올해 배정 대상" : "해당 없음" });

  const breakdown: CalcRow[] = [
    { label: "기본복지점수", value: points(result.base) },
    { label: "근속점수", value: points(result.seniority) },
    { label: "가족점수", value: points(result.family) },
  ];
  for (const item of result.extraItems) {
    breakdown.push({ label: item.label, value: `+ ${points(item.points)}` });
  }
  if (result.months < 12) {
    breakdown.push({
      label: "월할 계산",
      value: `${result.months}/12개월 (기본·근속·가족에만 적용, ${result.notProrated.join("·") || "추가 점수"}는 전액)`,
    });
  }
  breakdown.push({ label: "합계", value: `${points(result.total)} = ${formatWon(result.total)}` });

  const note = [
    `${office.basis.label} 기준입니다.`,
    "1점 = 1,000원이고, 쓰지 않은 점수는 다음 해로 넘어가지 않으며 현금으로 청구할 수 없습니다.",
    office.claimDeadline ? `자율항목 청구 마감은 ${office.claimDeadline}입니다.` : "",
    "개인 배정 점수는 교육청 맞춤형복지포털과 학교(기관) 복지 담당자에게서 확인하세요.",
  ]
    .filter(Boolean)
    .join(" ");

  return { headline: headline + unverified, conditions, breakdown, note };
}
