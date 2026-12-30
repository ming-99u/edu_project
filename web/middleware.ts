import { NextResponse, type NextRequest } from "next/server";
import { resultPathFor } from "@/lib/calc-param-route";
import { openCatPathFor } from "@/lib/open-cat";

/**
 * 조건이 붙은 주소를 **서버가 그리는 화면**으로 넘긴다. 지금은 두 가지다.
 *
 * 1) 계산기 — 조건이 담긴 계산기 주소를 서버가 계산하는 결과 화면으로 (`…/result`).
 *    왜 (2026-12-12 점검)
 *     - `/calculator/welfare` 는 배포 때 만든 정적 HTML 이라 어떤 조건으로 열어도
 *       화면 HTML 에는 기본값(서울·0년 = 1,300점)이 적혀 있었다. 계산은 브라우저에서만 하기 때문이다.
 *     - 그런데 llms.txt 는 "주소 파라미터로 조건을 담아 바로 계산"이라 안내한다. 자바스크립트를 실행하지
 *       않는 AI·검색 크롤러는 경기·12년 링크에서도 서울 1,300점을 그 조건의 답으로 인용했다(오답 인용).
 *     - 그래서 파라미터가 붙은 요청만 `…/result`(동적 화면)로 rewrite 한다. 브라우저 주소창은 그대로라
 *       화면 계산기는 예전처럼 `window.location.search` 로 조건을 채운다. 파라미터가 없으면 지금처럼
 *       정적 HTML 이 답한다 — 정적 캐시·Workers CPU 전략은 그대로다(docs/isr-cache.md).
 *
 * 2) `/open?cat=<분야>` — 배포 때 미리 그리는 분야 화면(`/open/cat/[slug]`)으로 (2026-12-30).
 *    왜 (2026-12-30 통합 점검 7번)
 *     - `/open` 은 정적 화면이라 서버가 `?cat=` 을 읽을 수 없고(읽으면 요청마다 SSR → 503 위험), 그 HTML 의
 *       title·description·canonical 이 어떤 분야로 들어와도 전체 목록 그대로였다.
 *     - 아는 분야(slug·분야명·라벨)만 분야 화면으로 넘긴다 — 모르는 값은 지금처럼 정적 `/open` 이 답하고
 *       브라우저가 전체 목록을 보여 준다. 주소창은 `/open?cat=…` 그대로다.
 *
 * 주의
 *  - 여기에 다른 화면을 넣지 않는다. 조건을 서버에서 읽는 화면이 늘면 요청마다 SSR 이 된다.
 *  - 규칙은 lib/calc-param-route.ts · lib/open-cat.ts 에 있다(테스트와 같은 규칙을 쓰기 위해).
 */
export function middleware(request: NextRequest) {
  const catPath = openCatPathFor(request.nextUrl.pathname, request.nextUrl.search);
  if (catPath) {
    const url = request.nextUrl.clone();
    url.pathname = catPath;
    // search 는 그대로 — 화면이 `?cat=` 값을 다시 읽어 같은 분야로 거른다
    return NextResponse.rewrite(url);
  }

  const target = resultPathFor(request.nextUrl.pathname, request.nextUrl.search);
  if (!target) return;

  const url = request.nextUrl.clone();
  url.pathname = target;
  // search 는 그대로 — 결과 화면이 조건을 읽어 계산한다
  return NextResponse.rewrite(url);
}

export const config = {
  matcher: ["/calculator/welfare", "/calculator/welfare/", "/open", "/open/"],
};
