// 2026-12-30 점검 — 교원모아 웹 수정 2건 (node tests/edu-1230.test.cjs)
//
// ① `/open?cat=<분야>` 의 title·description·canonical 이 `/open` 그대로였다.
//    /open 은 정적 화면이라 서버가 주소 조건을 읽을 수 없어(revalidate=false, Workers CPU 10ms),
//    middleware 가 아는 분야만 `/open/cat/[slug]`(배포 때 미리 그리는 분야 화면)로 넘긴다.
// ② `/api/programs` 가 `pageSize` 만 읽어 `?limit=50` 이 조용히 기본 30건이 됐다(다른 세 사이트는 limit).
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { lib } = require("./_load-ts.cjs");

const openCat = lib("open-cat");
const apiParams = lib("api-params");
const site = lib("site");

const ROOT = path.resolve(__dirname, "..");
const read = (rel) => fs.readFileSync(path.join(ROOT, rel), "utf8");

// ── ① /open?cat= → 분야 화면 ─────────────────────────────────
assert.equal(openCat.openCatPathFor("/open", "?cat=contract"), "/open/cat/contract", "영문 슬러그");
assert.equal(
  openCat.openCatPathFor("/open", `?cat=${encodeURIComponent("기간제·공무직")}`),
  "/open/cat/contract",
  "한글 분야명도 같은 화면",
);
assert.equal(openCat.openCatPathFor("/open/", "?cat=welfare"), "/open/cat/welfare", "끝 슬래시");
assert.equal(openCat.openCatPathFor("/open", "?cat=없는분야"), null, "모르는 값은 정적 /open 그대로");
assert.equal(openCat.openCatPathFor("/open", ""), null, "조건이 없으면 전체 목록");
assert.equal(openCat.openCatPathFor("/open", "?q=연가"), null, "분야 조건이 아니면 그대로");
assert.equal(openCat.openCatPathFor("/latest", "?cat=contract"), null, "다른 화면은 건드리지 않는다");

const welfare = site.categoryPageBySlug("welfare");
assert.ok(welfare, "분야 페이지 정의");
const title = openCat.openCatTitle(welfare, 6);
assert.match(title, /맞춤형복지/);
assert.match(title, /6건/);
assert.notEqual(title, openCat.openCatTitle(site.categoryPageBySlug("contract"), 40), "분야마다 다른 제목");

const desc = openCat.openCatDescription(welfare, 6);
assert.match(desc, /맞춤형복지/);
assert.match(desc, /6건/);
assert.ok(desc.length <= 150, `설명은 150자 안: ${desc.length}`);
assert.match(desc, /[.!?]$/, "문장으로 끝난다");

assert.equal(openCat.openCatCanonical(welfare), `${site.SITE_URL}/category/welfare`, "canonical 은 분야 고정 주소");

// middleware 가 실제로 분야 화면으로 넘기는지 — 규칙을 불러 라우팅을 확인한다
const middleware = read("middleware.ts");
assert.match(middleware, /openCatPathFor/);
assert.match(middleware, /"\/open"/, "matcher 에 /open 이 있어야 rewrite 가 걸린다");

// 분야 화면은 배포 때 미리 그려야 한다(revalidate=false + generateStaticParams)
const catPage = read("app/open/cat/[slug]/page.tsx");
assert.match(catPage, /export const revalidate = false/);
assert.match(catPage, /export function generateStaticParams/);
assert.match(catPage, /alternates: \{ canonical \}/);
assert.match(catPage, /initialCat=\{page.slug\}/, "서버 HTML 부터 그 분야만 그린다");

// ── ② pageSize · limit 별칭 ──────────────────────────────────
const params = (query) => new URLSearchParams(query);
assert.equal(apiParams.pageSizeOf(params("pageSize=50")), 50);
assert.equal(apiParams.pageSizeOf(params("limit=50")), 50, "다른 사이트에서 익힌 limit 별칭");
assert.equal(apiParams.pageSizeOf(params("pageSize=20&limit=50")), 20, "pageSize 가 있으면 그것");
assert.equal(apiParams.pageSizeOf(params("")), 30, "기본값");
assert.equal(apiParams.pageSizeOf(params("limit=999")), 100, "한 장 상한 100 은 그대로");
assert.equal(apiParams.pageSizeOf(params("pageSize=0")), 30, "0·음수는 기본값");
assert.equal(apiParams.pageSizeOf(params("limit=abc")), 30, "숫자가 아니면 기본값");

const route = read("app/api/programs/route.ts");
assert.match(route, /pageSizeOf\(searchParams/, "라우트가 같은 규칙을 쓴다");
assert.doesNotMatch(route, /parseInt\(searchParams\.get\("pageSize"\)/, "옛 단일 파라미터 파싱이 남아 있으면 안 된다");

console.log("edu-1230: ok");
