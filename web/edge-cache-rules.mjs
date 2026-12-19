/**
 * 엣지 캐시 판단 규칙 중 테스트가 직접 부르는 순수 함수 — 필터·검색 주소의 noindex 머리표 (2026-12-19).
 *
 * 교원모아의 홈·목록 화면은 `?cat=`·`?q=`·`?sort=` 같은 조건을 **브라우저에서만** 읽는다.
 * 서버는 조건과 무관하게 같은 HTML 을 주므로, 그 주소가 그대로 색인되면 같은 목록이 여러 주소로
 * 중복 색인된다(복지모아 `gov_project/web/edge-cache-rules.mjs` 와 같은 규칙).
 * canonical 은 화면이 이미 쿼리 없는 주소로 정한다 — 여기서는 색인에서만 빼고 링크는 따라가게 둔다(follow).
 *
 * 이 파일은 OpenNext 산출물을 import 하지 않는다 — edge-cache.mjs 는 빌드 전에 테스트가 부를 수 없어서,
 * 판단만 순수 함수로 떼어 두었다(tests/noindex-1219.test.cjs).
 */

/** 목록·필터 화면 경로 — 여기에 붙은 조건 쿼리만 noindex */
const FILTER_PATHS = [/^\/$/, /^\/open\/?$/, /^\/latest\/?$/, /^\/category\//, /^\/region\//];

/** 같은 목록을 다른 주소로 다시 그리는 조건 키 */
const FILTER_KEYS = ["cat", "q", "sort", "region", "aud", "all", "offset", "district"];

/**
 * 필터·검색 주소에 붙일 X-Robots-Tag 값 — 조건이 없거나 필터 화면이 아니면 null.
 * @param {URL} url
 * @returns {string | null}
 */
export function duplicateQueryHeader(url) {
  if (!FILTER_PATHS.some((re) => re.test(url.pathname))) return null;
  if (!url.search || url.search === "?") return null;
  const params = new URLSearchParams(url.search);
  if (!FILTER_KEYS.some((key) => params.has(key))) return null;
  return "noindex, follow";
}
