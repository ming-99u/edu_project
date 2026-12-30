/**
 * 공개 API 의 목록 파라미터 — `pageSize` 와 `limit` 을 같은 뜻으로 읽는다 (2026-12-30).
 *
 * 2026-12-30 통합 점검: 네 사이트의 `/api/programs` 가 서로 다른 이름을 받고 있었다.
 *  · 복지모아·공공임대모아 — `limit`(= `pageSize` 별칭)
 *  · 교원모아 — **`pageSize` 만** (`?limit=50` 은 조용히 무시되고 기본 30건)
 *  · 비즈모아 — 목록은 `limit` 만(`pageSize` 무시)
 * 한 사이트에서 익힌 파라미터를 다른 사이트에 쓰는 에이전트는 적은 결과를 받고도 그걸 정상으로 읽는다.
 * 그래서 교원모아도 `limit` 을 별칭으로 받는다. 한 장 상한(100)은 그대로 둔다 — 응답 크기·CPU 보호.
 *
 * 순수 함수다(Next·DB 를 모른다) — 라우트와 테스트(tests/edu-1230.test.cjs)가 같은 규칙을 쓴다.
 */

/** 목록 한 장 크기 — `pageSize` 가 있으면 그것, 없으면 `limit`, 둘 다 없으면 기본값 */
export function pageSizeOf(
  params: { get(name: string): string | null },
  fallback = 30,
  max = 100,
): number {
  const raw = params.get("pageSize") ?? params.get("limit");
  const value = Number.parseInt(raw ?? "", 10);
  if (!Number.isFinite(value) || value <= 0) return fallback;
  return Math.min(value, max);
}
