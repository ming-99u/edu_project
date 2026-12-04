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
 * 이 파일은 wrangler.jsonc 의 main 이다. .open-next/worker.js(OpenNext 산출물)를 감싼다.
 */
import worker from "./.open-next/worker.js";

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

/** 엣지 캐시 유지 시간(초). 자료가 하루 한 번 바뀌므로 1시간이면 충분하고, 배포 직후 묵은 화면도 1시간 안에 정리된다 */
const EDGE_TTL = 3600;

function isPublicPath(pathname) {
  return PUBLIC_PATH.some((re) => re.test(pathname));
}

/** 이 요청의 응답을 엣지에 둘 수 있는가 */
function cacheableRequest(request, url) {
  if (request.method !== "GET") return false;
  // 조건별 화면은 주소마다 응답이 다르고(홈 ?q= 등) 개인 조건이 섞일 수 있다 — 캐시하지 않는다
  if (url.search) return false;
  if (!isPublicPath(url.pathname)) return false;
  // RSC·prefetch 는 Next 클라이언트 이동용 응답이라 모양이 다르다 — 그대로 Worker 로 보낸다
  if (
    request.headers.get("RSC") ||
    request.headers.get("Next-Router-Prefetch") ||
    request.headers.get("Next-Router-State-Tree")
  ) {
    return false;
  }
  // 문서 요청만 (이미지·JSON 등은 각자의 캐시 규칙을 따른다)
  const accept = request.headers.get("Accept") || "";
  if (accept && !accept.includes("text/html")) return false;
  return true;
}

const edgeCacheWorker = {
  async fetch(request, env, ctx) {
    let url;
    try {
      url = new URL(request.url);
    } catch {
      return worker.fetch(request, env, ctx);
    }

    if (!cacheableRequest(request, url)) {
      return worker.fetch(request, env, ctx);
    }

    // 캐시 키 — 쿠키·헤더를 빼고 주소와 배포 버전만. 버전이 바뀌면 새 키라 옛 화면이 나오지 않는다.
    const version = env?.CF_VERSION_METADATA?.id || "local";
    const key = new Request(`https://edge-cache.internal/${version}${url.pathname}`, { method: "GET" });
    const cache = caches.default;

    const hit = await cache.match(key);
    if (hit) {
      const res = new Response(hit.body, hit);
      res.headers.set("X-Edge-Cache", "HIT");
      return res;
    }

    const response = await worker.fetch(request, env, ctx);
    const type = response.headers.get("content-type") || "";
    // 개인화 응답(Set-Cookie)·오류·비HTML 은 캐시하지 않는다
    if (response.status !== 200 || !type.includes("text/html") || response.headers.has("set-cookie")) {
      return response;
    }

    const headers = new Headers(response.headers);
    // 브라우저는 5분, 엣지는 1시간. 그 사이 요청은 Worker 를 아예 부르지 않는다.
    headers.set("Cache-Control", `public, max-age=300, s-maxage=${EDGE_TTL}`);
    // Vary 가 남아 있으면 Cache API 가 헤더별로 다른 항목을 찾는다 — 주소로만 나눠 담는다
    headers.delete("Vary");
    headers.set("X-Edge-Cache", "MISS");
    const out = new Response(response.body, { status: response.status, headers });
    ctx.waitUntil(cache.put(key, out.clone()));
    return out;
  },
};

export default edgeCacheWorker;
