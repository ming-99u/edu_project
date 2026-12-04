/**
 * '내년 대비' 허브의 대상 연도 — 매년 11월에 다음 해로 자동 전환된다 (2026-12-04).
 *
 * 왜 필요한가
 *  연말이 되면 "내년에는 얼마로 바뀌지"를 찾는 사람이 늘어난다. 그런데 `2027` 같은 연도를 코드에
 *  박아 두면 그해가 지나는 순간 페이지가 낡는다. 그래서 연도는 **볼 때마다 계산**하고,
 *  화면 문구도 그 값을 쓴다. 배포는 매일 도니 11월 1일이 지나면 자동으로 다음 해 허브가 된다.
 *
 * 기준 (한국 시간)
 *  · 11~12월 : 다음 해 준비 시즌 — "2027년, 무엇이 달라지나요"
 *  · 1~2월   : 새 학년도·새 기준이 시행되는 시즌 — 같은 해(2027) 기준
 *  · 3~10월  : 다음 해(2028) 허브를 계속 열어 두되, 아직 발표 전임을 분명히 적는다
 */

export type NextYearPhase = "prepare" | "in-effect" | "early";

export function nextYearInfo(now: Date = new Date()): { year: number; phase: NextYearPhase; season: boolean } {
  // 서버(UTC 러너)와 브라우저가 같은 달을 보도록 한국 시간으로 옮겨 읽는다
  const kst = new Date(now.getTime() + 9 * 3600e3);
  const y = kst.getUTCFullYear();
  const m = kst.getUTCMonth() + 1;
  if (m >= 11) return { year: y + 1, phase: "prepare", season: true }; // 연말 — 내년 준비
  if (m <= 2) return { year: y, phase: "in-effect", season: true }; // 연초 — 새 기준 시행
  return { year: y + 1, phase: "early", season: false }; // 그 밖 — 내년 허브는 아직 발표 전
}

/** 허브 맨 위 문구 — 시즌에 따라 말이 달라진다 */
export function nextYearLead(phase: NextYearPhase, year: number): string {
  if (phase === "prepare") return `${year}년부터 달라지는 기준을 미리 정리했어요. 확정된 것과 아직 발표 전인 것을 구분해 표시합니다.`;
  if (phase === "in-effect") return `${year}년 기준이 시행되고 있어요. 지난해와 달라진 점을 확인하고, 아직 발표 전인 항목은 표시해 두었어요.`;
  return `${year}년 기준은 아직 대부분 발표 전이에요. 지금까지 확정된 제도 일정만 모아 두었고, 발표되는 대로 이 페이지에 채웁니다.`;
}
