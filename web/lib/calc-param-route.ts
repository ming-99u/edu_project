/**
 * 조건이 붙은 계산기 주소를 **서버가 계산하는 결과 화면**으로 보낼지 정하는 규칙.
 *
 * middleware.ts 와 테스트(tests/calc-result.test.cjs)가 같은 규칙을 쓰도록 여기에 모은다.
 *   - 파라미터가 없으면 → 정적 계산기 화면(예전 그대로)
 *   - 계산기 파라미터가 하나라도 붙으면 → `…/result` (동적, 서버가 조건으로 계산)
 *   - utm_source·fbclid 처럼 계산기와 무관한 파라미터만 붙었으면 → 정적 화면
 *
 * 이 파일은 Next·DB 를 모르는 순수 함수다.
 */

/** 결과 화면이 있는 계산기 — 키가 하나라도 붙으면 결과 화면으로 보낸다 */
export const PARAM_CALCS: Record<string, readonly string[]> = {
  "/calculator/welfare": [
    "office",
    "years",
    "spouse",
    "dependents",
    "children",
    "hire",
    "hireMonth",
    "fixed",
    "months",
    "health",
    "optout",
  ],
};

/** 이 요청을 결과 화면으로 보낼 때의 경로 — 아니면 null */
export function resultPathFor(pathname: string, search: string): string | null {
  if (!search || search === "?") return null;
  const bare = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  const keys = PARAM_CALCS[bare];
  if (!keys) return null;
  const params = new URLSearchParams(search.startsWith("?") ? search.slice(1) : search);
  if (!keys.some((key) => params.has(key))) return null;
  return `${bare}/result`;
}
