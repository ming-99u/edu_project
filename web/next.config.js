/** @type {import('next').NextConfig} */

/**
 * 모든 응답에 붙는 보안 헤더.
 *  - X-Frame-Options: DENY — 다른 사이트가 우리 화면을 iframe 에 넣어 클릭을 가로채지 못하게(클릭재킹)
 *  - X-Content-Type-Options: nosniff — 브라우저가 Content-Type 을 무시하고 파일을 해석하지 않게
 *  - Referrer-Policy — 바깥으로 나갈 때 경로·검색어는 빼고 출처만 알려 준다
 *  - Permissions-Policy — 이 사이트가 쓰지 않는 기기 기능(카메라·마이크·위치 등)은 끈다
 *  - Strict-Transport-Security — 한 번 HTTPS 로 온 브라우저는 계속 HTTPS 로만
 */
const securityHeaders = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()" },
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains; preload" },
  { key: "X-DNS-Prefetch-Control", value: "on" },
];

/**
 * 개인화 화면·개인 데이터 API 는 **어디에도 저장하지 않는다.**
 * 브라우저 캐시·중간 프록시가 남기면, 같은 기기를 다음에 쓰는 사람이 앞사람의 찜·조건·이메일을 본다.
 */
const noStore = [{ key: "Cache-Control", value: "private, no-store, max-age=0, must-revalidate" }];

/**
 * 공개 읽기 API 의 CORS — 허용 출처는 요청 Origin 을 보고 응답 코드(lib/api-guard.ts)가 정한다.
 * 여기서는 프리플라이트에 필요한 메서드·헤더만 알려 준다. `Access-Control-Allow-Origin: *` 는
 * 어느 사이트든 목록 JSON 을 읽어 갈 수 있어 2026-12-03 에 걷어냈다.
 */
const publicCors = [
  { key: "Access-Control-Allow-Methods", value: "GET,OPTIONS" },
  { key: "Access-Control-Allow-Headers", value: "Content-Type" },
];

const PERSONAL_PATHS = [
  "/mypage",
  "/mypage/:path*",
  "/admin",
  "/admin/:path*",
];

const PERSONAL_APIS = [
  "/api/notify-prefs",
  "/api/profile",
  "/api/bookmarks",
  "/api/push/:path*",
  "/api/account",
  "/api/match",
];

// 예전에 퍼진 글별 공유 이미지 주소는 기본 이미지로
const LEGACY_REDIRECTS = [{ source: "/og", destination: "/og-default.png", permanent: true }];

/**
 * 분야 이름(한글)으로 추측한 주소 → 영문 슬러그 주소 (301 영구 이동, 2026-12-28).
 *
 * 12-22~25 통합 점검 스크립트가 `/category/기간제·공무직` · `/category/연수·자격` 으로 잘못 들어가
 * 404(GA4 404 노이즈 14뷰)가 났다. 실제 분야 주소는 영문 슬러그(`/category/contract`·`/category/training`)다.
 * 누가 검색·AI 답변에서 한글 주소로 들어와도 살아나게 6개 분야 모두 301 로 보낸다.
 * source 는 반드시 **URL 인코딩한 모양**으로 적는다 — Next 는 들어온 경로의 인코딩된 값과 맞춘다
 * (복지모아 next.config.js 의 지역 이름 리다이렉트와 같은 방식).
 */
const CATEGORY_LABEL_SLUGS = {
  맞춤형복지: "welfare",
  "복무·휴가": "leave",
  "수당·급여": "pay",
  "연수·자격": "training",
  "기간제·공무직": "contract",
  "제휴·생활": "partner",
};
const categoryRedirects = Object.entries(CATEGORY_LABEL_SLUGS).map(([label, slug]) => ({
  source: `/category/${encodeURIComponent(label)}`,
  destination: `/category/${slug}`,
  statusCode: 301,
}));

const nextConfig = {
  distDir: process.env.NEXT_DIST_DIR || ".next",
  // 서버가 Next.js 라는 사실을 헤더로 알리지 않는다 (버전별 취약점 스캔의 실마리)
  poweredByHeader: false,
  // 외부 이미지 허용 도메인 (Next 16: images.domains 제거 → remotePatterns)
  images: {
    remotePatterns: [{ protocol: "https", hostname: "lh3.googleusercontent.com" }],
  },
  // 환경변수 (클라이언트 노출 허용)
  env: {
    NEXT_PUBLIC_URL: process.env.NEXT_PUBLIC_URL,
    NEXT_PUBLIC_ADSENSE_ID: process.env.NEXT_PUBLIC_ADSENSE_ID,
    NEXT_PUBLIC_OPERATOR_NAME: process.env.NEXT_PUBLIC_OPERATOR_NAME,
    NEXT_PUBLIC_CONTACT_EMAIL: process.env.NEXT_PUBLIC_CONTACT_EMAIL,
    NEXT_PUBLIC_GA_ID: process.env.NEXT_PUBLIC_GA_ID,
  },
  // vercel.json 에 있던 것 — Cloudflare 에서도 같게 돌도록 Next 설정으로 옮김
  async rewrites() {
    return [{ source: "/sitemap.xml", destination: "/api/sitemap" }];
  },
  // 예전에 퍼진 글별 공유 이미지 주소는 기본 이미지로 · 한글 분야 주소는 영문 슬러그로 301(2026-12-28)
  async redirects() {
    return [...LEGACY_REDIRECTS, ...categoryRedirects];
  },
  async headers() {
    return [
      { source: "/:path*", headers: securityHeaders },
      { source: "/api/:route(programs|stats|post|sitemap)/:path*", headers: publicCors },
      ...[...PERSONAL_PATHS, ...PERSONAL_APIS].map((source) => ({ source, headers: noStore })),
    ];
  },
};

module.exports = nextConfig;
