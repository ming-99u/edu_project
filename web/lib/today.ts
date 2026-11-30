/**
 * 오늘 날짜(한국 시간, YYYY-MM-DD).
 *
 * ISR 페이지가 "기준일"을 계산할 때 시각을 읽는 곳을 한 군데로 모은다. 컴포넌트 본문에서 Date.now() 를
 * 직접 부르면 react-hooks/purity 규칙에 걸리고, 화면마다 시간대 계산이 흩어지면 하루가 어긋난다.
 * (KST 는 UTC+9 고정 — 서머타임이 없다.)
 */
export function kstToday(): string {
  return new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);
}
