/**
 * `/open?cat=` 분야 화면의 검색 제목·설명·대표 주소 (2026-12-30).
 *
 * 2026-12-30 통합 점검: `/open?cat=contract` 는 분야 필터가 동작하는데도 `<title>`·`meta description`·
 * `canonical` 이 `/open` 그대로였다. 크롤러·AI 에이전트가 분야 착지 주소를 인용해도 "전체 목록"으로만
 * 보였다(7번 항목).
 *
 * `/open` 은 배포 때 HTML 을 만드는 정적 화면(revalidate=false)이라 요청마다 주소 조건을 서버가 읽을 수
 * 없다 — 서버가 `searchParams` 를 읽으면 그 화면이 요청마다 다시 그려져 Workers 무료 CPU 10ms 를 넘고
 * 503(error 1102)이 난다(docs/isr-cache.md). 그래서 middleware 가 `?cat=<아는 분야>` 요청만
 * `/open/cat/<slug>` 로 넘긴다. 그 화면은 배포 때 6개 분야를 미리 그려 두고 분야별 metadata 를 단다.
 * 주소창은 `/open?cat=…` 그대로다.
 *
 * canonical 은 분야 고정 주소(`/category/<slug>`)를 가리킨다 — 같은 분야를 두 주소로 색인하지 않게
 * (분야 착지 주소는 이미 /category/<slug> 다).
 *
 * 순수 함수다 — middleware·화면과 테스트(tests/edu-1230.test.cjs)가 같은 규칙을 쓴다.
 */
import { categoryFromQuery } from "./open-hub";
import { SITE_URL, type CategoryPage } from "./site";

/** `/open?cat=<아는 분야>` → 미리 그려 둔 분야 화면 경로. 아니면 null(정적 `/open` 그대로) */
export function openCatPathFor(pathname: string, search: string): string | null {
  const bare = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  if (bare !== "/open") return null;
  if (!search || search === "?") return null;
  const params = new URLSearchParams(search.startsWith("?") ? search.slice(1) : search);
  const page = categoryFromQuery(params.get("cat"));
  return page ? `/open/cat/${page.slug}` : null;
}

/** 분야 화면의 대표 주소 — 분야 고정 주소(/category/<slug>) */
export function openCatCanonical(page: CategoryPage): string {
  return `${SITE_URL}/category/${page.slug}`;
}

/** 분야 화면의 검색 제목 — "기간제·공무직 교직원 자료 — 지금 확인할 수 있는 40건" */
export function openCatTitle(page: CategoryPage, count: number): string {
  return `${page.label} 교직원 자료 — 지금 확인할 수 있는 ${count}건`;
}

/** 분야 화면의 설명 — 분야 소개 + 지금 볼 수 있는 건수(문장으로 끝난다) */
export function openCatDescription(page: CategoryPage, count: number): string {
  const head = `교원모아가 모은 ${page.label} 분야 교직원 자료 중 신청 기간이 지나지 않은 ${count}건을 한 화면에 정리했어요.`;
  const intro = page.intro.trim();
  const text = intro ? `${head} ${intro}` : head;
  // 설명은 150자 안에서 문장 단위로 자른다 — 문장 중간에서 끊지 않는다
  if (text.length <= 150) return text;
  const sentences = text.match(/[^.!?]+[.!?]?/g) ?? [text];
  let out = "";
  for (const sentence of sentences) {
    if ((out + sentence).trim().length > 150) break;
    out += sentence;
  }
  return (out.trim() || head).replace(/\s+/g, " ");
}
