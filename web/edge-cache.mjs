/**
 * Cloudflare Edge 캐시 — 화면 HTML 을 CDN 앞단에서 바로 내보낸다.
 *
 * 왜 필요한가 (2026-12-04)
 *  네 사이트는 배포 때 HTML 을 다 만들어 두지만(revalidate=false), 그 HTML 은 OpenNext Worker 가
 *  R2 캐시에서 꺼내 온다. 그래서 요청마다 Worker → R2 왕복이 붙고, Cloudflare 는 Worker 응답을
 *  기본으로 CDN 에 캐시하지 않는다(cf-cache-status 가 비어 있었다). 홈 첫 응답이 1초를 넘던 이유다.
 *
 *  자료는 하루 한 번(06:10 수집 → 재배포)만 바뀐다. 그래서 공개 화면 HTML 은 1시간 동안 엣지에
 *  그대로 두어도 된다. 캐시 키에 배포 버전(CF_VERSION_METADATA.id)을 넣어 두므로, 새 배포가 나가면
 *  새 키로 다시 채우고 옛 항목은 TTL 이 지나며 저절로 빠진다(배포 직후에도 묵은 화면이 남지 않는다).
 *
 * 캐시하지 않는 것 — 절대
 *  · /admin · /api · /auth · /me · /mypage · /community (개인·회원 데이터, 세션 의존)
 *  · 쿼리스트링이 붙은 주소 (?q=·?cat= 등 조건별 화면)
 *  · RSC·prefetch 요청 (클라이언트 이동용 응답은 모양이 다르다)
 *  · Set-Cookie 가 붙은 응답, 200 이 아닌 응답
 *
 * 2026-12-19: `?cat=`·`?q=` 같은 필터·검색 주소는 서버가 거르지 않고 같은 목록 HTML 을 주므로,
 * 응답에 `X-Robots-Tag: noindex, follow` 를 붙여 중복 색인을 막는다(판단은 edge-cache-rules.mjs).
 *
 * 이 파일은 wrangler.jsonc 의 main 이다. .open-next/worker.js(OpenNext 산출물)를 감싼다.
 */
import worker from "./.open-next/worker.js";
import { duplicateQueryHeader } from "./edge-cache-rules.mjs";

// wrangler.jsonc 의 Durable Object 바인딩(NEXT_CACHE_DO_QUEUE — ISR 재생성 큐)은
// 엔트리포인트에서 그 클래스를 내보내야 배포된다. OpenNext 산출물의 것을 그대로 다시 내보낸다.
export { DOQueueHandler } from "./.open-next/worker.js";

/** 공개 화면 — 여기 있는 경로만 엣지 캐시 대상 */
const PUBLIC_PATH = [
  /^\/$/,
  /^\/latest\/?$/,
  /^\/open\/?$/,
  /^\/next-year\/?$/,
  /^\/timeline\/?$/,
  /^\/compare(\/|$)/,
  /^\/calculator(\/|$)/,
  /^\/category\//,
  /^\/region\//,
  /^\/post\//,
  /^\/about\/?$/,
  /^\/terms\/?$/,
  /^\/privacy\/?$/,
  /^\/contact\/?$/,
];

/** 엣지 캐시 유지 시간(초). 자료가 하루 한 번 바뀌고, 캐시 키에 배포 판이 들어가 새 배포에는 새 HTML 을 쓴다.
 *  (2026-12-12: 1시간 → 하루. 같은 화면을 다시 만들 일이 없어 Worker → R2 읽기가 그만큼 줄어든다) */
const EDGE_TTL = 86400;

/** 공개 파일 — 크롤러가 자주 받는 sitemap · rss · llms. 화면과 같은 하루 TTL */
const PUBLIC_FILES = [/^\/sitemap\.xml$/, /^\/rss\.xml$/, /^\/llms\.txt$/];

/**
 * 엣지에 담아도 되는 공개 읽기 API — 로그인·개인 조건이 없는 JSON 만.
 * `/api/auth/*`·`/api/community/*`·`/api/account`·`/api/bookmarks` 처럼 세션이 걸린 것은 절대 넣지 않는다.
 */
const PUBLIC_APIS = [
  /^\/api\/programs$/,
  /^\/api\/stats$/,
  /^\/api\/post$/,
  /^\/api\/post\/related$/,
  /^\/api\/calc\/related$/,
];

/** 공개 API TTL — 화면 하단 칸·목록 JSON 은 배포 전까지 그대로라 화면과 같은 시간을 쓴다 */
const EDGE_API_TTL = EDGE_TTL;

function isPublicPath(pathname) {
  return PUBLIC_PATH.some((re) => re.test(pathname));
}

/**
 * 이 요청을 엣지에 담을 수 있는가 — 담을 수 있으면 종류("html" | "file" | "api"), 아니면 null.
 *
 * 2026-12-12 (전송량 절감) — 예전에는 화면 HTML 만 담았다. 그래서 sitemap·rss·llms 와 공개 API 는
 * 요청마다 Worker → R2(Next 캐시) → (캐시가 비면) Supabase 로 갔다. 공개 읽기만 골라 함께 담는다.
 */
function cacheKind(request, url) {
  if (request.method !== "GET") return null;
  const path = url.pathname;
  // 개인·운영 경로는 어떤 경우에도 캐시하지 않는다 — 아래 공개 API 허용 목록만 예외
  if (/^\/(api|admin|auth|me|mypage)(\/|$)/.test(path)) {
    return PUBLIC_APIS.some((re) => re.test(path)) ? "api" : null;
  }
  if (PUBLIC_FILES.some((re) => re.test(path))) return "file";
  if (url.search) return null; // 조건별 화면(홈 ?q= 등)은 응답이 다르다
  if (!isPublicPath(path)) return null;
  // RSC·prefetch 는 Next 클라이언트 이동용 응답이라 모양이 다르다 — 그대로 Worker 로 보낸다
  if (
    request.headers.get("RSC") ||
    request.headers.get("Next-Router-Prefetch") ||
    request.headers.get("Next-Router-State-Tree")
  ) {
    return null;
  }
  // 화면 문서 요청만 (이미지·JSON 등은 각자의 캐시 규칙을 따른다)
  //  2026-12-13: `Accept: */*`(curl·일부 AI 크롤러)를 화면 요청에서 빼 두었더니 워커를 그대로 지나가
  //  Next 가 붙인 `s-maxage=31536000`(1년)이 그대로 나가고 `x-edge-cache` 도 없었다 — 같은 주소가
  //  클라이언트에 따라 다른 캐시 규칙을 받았다. `*/*`·헤더 없음은 화면 후보로 보고, 아래 content-type
  //  검사(200 + text/html)에서 아닌 것은 걸러 낸다.
  const accept = request.headers.get("Accept") || "";
  if (accept && !accept.includes("text/html") && !accept.includes("*/*")) return null;
  return "html";
}

const edgeCacheWorker = {
  async fetch(request, env, ctx) {
    let url;
    try {
      url = new URL(request.url);
    } catch {
      return worker.fetch(request, env, ctx);
    }

    const kind = cacheKind(request, url);
    /** 필터·검색 주소는 같은 내용이 여러 주소로 색인되지 않게 noindex 를 붙인다(색인에서만 빼고 링크는 따라가게) */
    const noindex = duplicateQueryHeader(url);
    const withNoindex = (response) => {
      if (!noindex) return response;
      try {
        const copy = new Response(response.body, response);
        copy.headers.set("X-Robots-Tag", noindex);
        return copy;
      } catch {
        return response;
      }
    };
    if (!kind) {
      return withNoindex(await worker.fetch(request, env, ctx));
    }

    // 캐시 키 — 쿠키·헤더를 빼고 주소와 배포 버전만. 버전이 바뀌면 새 키라 옛 화면이 나오지 않는다.
    //  · api 는 조건(?cat=·?slug=)과 출처(Origin)까지 넣는다 — 조건마다 답이 다르고 CORS 헤더가 출처별이다.
    const version = env?.CF_VERSION_METADATA?.id || "local";
    const suffix = kind === "api" ? `${url.search}${url.search ? "&" : "?"}origin=${encodeURIComponent(request.headers.get("Origin") || "")}` : "";
    const key = new Request(`https://edge-cache.internal/${version}${url.pathname}${suffix}`, { method: "GET" });
    const cache = caches.default;

    const hit = await cache.match(key);
    if (hit) {
      const res = new Response(hit.body, hit);
      res.headers.set("X-Edge-Cache", "HIT");
      return withNoindex(res);
    }

    const response = await worker.fetch(request, env, ctx);
    const type = response.headers.get("content-type") || "";
    const typeOk =
      kind === "html"
        ? type.includes("text/html")
        : kind === "file"
          ? type.includes("xml") || type.includes("text/plain")
          : type.includes("application/json");
    const noStore = (response.headers.get("cache-control") || "").includes("no-store");
    // 개인화 응답(Set-Cookie)·오류·종류가 다른 응답은 캐시하지 않는다
    if (response.status !== 200 || !typeOk || noStore || response.headers.has("set-cookie")) {
      return withNoindex(response);
    }

    const headers = new Headers(response.headers);
    // 화면은 브라우저 5분·엣지 하루, API·파일은 엣지만(브라우저는 각 라우트의 헤더를 따른다)
    const ttl = kind === "api" ? EDGE_API_TTL : EDGE_TTL;
    headers.set(
      "Cache-Control",
      kind === "html"
        ? `public, max-age=300, s-maxage=${ttl}, stale-while-revalidate=${ttl}`
        : `public, s-maxage=${ttl}, stale-while-revalidate=${ttl}`,
    );
    // Vary 가 남아 있으면 Cache API 가 헤더별로 다른 항목을 찾는다 — 주소로만 나눠 담는다
    headers.delete("Vary");
    headers.set("X-Edge-Cache", "MISS");
    const out = new Response(response.body, { status: response.status, headers });
    ctx.waitUntil(cache.put(key, out.clone()));
    return withNoindex(out);
  },
};

export default edgeCacheWorker;
