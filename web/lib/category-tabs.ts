/**
 * 분야 탭(전체·맞춤형복지·복무·휴가·수당·급여·연수·자격·기간제·공무직·제휴·생활)에 무엇을 보여 줄지.
 *
 * 0건 분야는 탭에서 뺀다 — 숫자 없는 탭을 눌러도 빈 목록이라 방문자가 헛걸음한다(2026-12-07).
 * 홈의 필터 탭(HomeClient)과 지역 허브의 탭(RegionCategoryTabs)이 같은 규칙을 쓰도록 여기 모았다.
 *
 * 건수를 아직 못 읽었거나(stats 없음) 조회가 실패해 빈 객체가 왔을 때는 예전처럼 분야를 모두
 * 보여 준다 — "모른다"를 "0건"으로 오해해 탭을 지우면, 잠깐의 DB 장애가 화면에서 분야를 없앤다.
 */
import { ALL_CATEGORIES } from "./constants";

export type CategoryTab = (typeof ALL_CATEGORIES)[number];

/** 건수 표를 실제로 읽었는지 — 빈 객체({})는 조회 실패로 본다 */
function knownCounts(counts: Record<string, number> | undefined | null) {
  if (!counts) return null;
  return Object.keys(counts).length > 0 ? counts : null;
}

/**
 * 보여 줄 분야 탭.
 *
 * @param counts 분야별 건수. 없거나 빈 객체면 분야를 모두 보여 준다.
 * @param activeCat 지금 보고 있는 분야 — 0건이어도 남긴다(주소로 바로 들어왔을 때 탭이 사라지면 길을 잃는다).
 */
export function visibleCategoryTabs(
  counts: Record<string, number> | undefined | null,
  activeCat?: string
): CategoryTab[] {
  const known = knownCounts(counts);
  if (!known) return [...ALL_CATEGORIES];
  return ALL_CATEGORIES.filter(
    ({ name }) => name === "전체" || name === activeCat || (known[name] ?? 0) > 0
  );
}
