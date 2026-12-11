import { NextResponse, type NextRequest } from "next/server";
import { searchRedirectPath } from "@/lib/redirects";

/**
 * `/search` → `/?q=` 로 영구 이동(301).
 *
 * 교원모아는 검색을 홈에서 한다(`/?q=`). 그런데 다른 사이트(복지모아)처럼 `/search` 로 들어오는
 * 옛 링크·검색 결과·에이전트 호출이 404 를 받고 있었다(2026-12-11 점검). q 만 넘겨 준다.
 */
export function GET(request: NextRequest) {
  const url = new URL(request.url);
  const target = new URL(searchRedirectPath(url.search), url.origin);
  return NextResponse.redirect(target, 301);
}
