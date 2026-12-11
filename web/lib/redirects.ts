/**
 * 옛 주소 → 지금 주소 정리 — 2026-12-11 점검.
 *
 * 검색·에이전트·옛 링크가 `/search?q=…` 로 들어오는데 교원모아에는 `/search` 화면이 없어 404 였다
 * (검색은 홈이 `/?q=` 로 한다). 한 번 301 로 보내면 브라우저·검색엔진이 그 주소를 기억한다.
 *
 * 판단은 이 파일(순수 함수)이 하고, 라우트(`app/search/route.ts`)는 결과를 301 로 돌려주기만 한다 —
 * 규칙을 테스트에서 그대로 확인할 수 있게.
 */

/** "/search?q=연가" → "/?q=연가" · 검색어가 없으면 "/" (다른 조건은 버린다 — 홈이 받는 것은 q 뿐) */
export function searchRedirectPath(search: string): string {
  const raw = String(search ?? "");
  const params = new URLSearchParams(raw.startsWith("?") ? raw.slice(1) : raw);
  const q = (params.get("q") ?? "").trim();
  return q ? `/?q=${encodeURIComponent(q)}` : "/";
}
