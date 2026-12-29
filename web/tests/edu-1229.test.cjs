// 2026-12-29 점검 — 교원모아 수정 (doc-type · /open?cat= · /api/programs headline · Analytics config)
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { lib } = require("./_load-ts.cjs");

const docType = lib("doc-type");
const openHub = lib("open-hub");

const GNE_JOB_NAME =
  "2027년 제1회 경상남도교육청 교육공무직원 채용 1차 필기시험 합격자 발표 및 2차 면접시험 시행계획";

test("doc-type — 채용·시험 '시행계획' 제목은 공고형(notice)", () => {
  assert.equal(docType.docKind(GNE_JOB_NAME), "notice");
  assert.equal(docType.docKind("2027년 제1회 ○○교육청 교육공무직원 채용시험 시행계획 공고"), "notice");
  assert.equal(docType.docKind("2027학년도 기간제교원 채용 필기시험 시행계획"), "notice");
});

test("doc-type — 채용과 무관한 '전보시행 계획'·다른 자료형 낱말은 자료형 유지", () => {
  assert.equal(docType.docKind("2027년 교육공무직원 전보시행 계획"), "material");
  assert.equal(docType.docKind("2027년 채용 운영계획"), "material");
  assert.equal(docType.docKind("2026년 교육공무직원 맞춤형복지제도 운영계획"), "material");
  assert.equal(docType.docKind("2026년 단체협약 해설 및 이행계획"), "material");
});

test("open-hub — ?cat= 슬러그·분야명을 분야로 풀고 그 분야 행만 남긴다", () => {
  const rows = [
    { slug: "a", name: "채용 공고", category: "기간제·공무직", apply_end: "2026-12-30" },
    { slug: "b", name: "연가 안내", category: "복무·휴가", apply_end: "2026-12-30" },
    { slug: "c", name: "공무직 수당", category: "기간제·공무직", apply_end: "2026-12-31" },
  ];
  for (const cat of ["contract", "기간제·공무직"]) {
    const { rows: picked, page } = openHub.filterRowsByCategory(rows, cat);
    assert.equal(page?.slug, "contract");
    assert.deepEqual(picked.map((r) => r.slug), ["a", "c"]);
  }
  const none = openHub.filterRowsByCategory(rows, "");
  assert.equal(none.page, null);
  assert.equal(none.rows.length, 3);
  const unknown = openHub.filterRowsByCategory(rows, "없는분야");
  assert.equal(unknown.page, null);
  assert.equal(unknown.rows.length, 3);
});

test("/open — ?cat= 필터를 실제로 반영한다 (OpenClient 가 주소를 읽어 거름)", () => {
  const client = fs.readFileSync(path.join(__dirname, "../app/open/OpenClient.tsx"), "utf8");
  assert.match(client, /useUrlParams\(\)/);
  assert.match(client, /params\.get\("cat"\)/);
  assert.match(client, /filterRowsByCategory\(rows, cat\)/);
  const page = fs.readFileSync(path.join(__dirname, "../app/open/page.tsx"), "utf8");
  assert.match(page, /<OpenClient rows=\{slim\}/);
});

test("/api/programs — 목록 select 가 guide.headline 을 꺼내고 레코드에 headline 을 싣는다", () => {
  const source = fs.readFileSync(path.join(__dirname, "../lib/db.ts"), "utf8");
  assert.match(source, /PROGRAM_LIST_COLUMNS_WITH_HEADLINE = `\$\{PROGRAM_LIST_COLUMNS\},headline:guide->>headline`/);
  assert.match(source, /\.select\(PROGRAM_LIST_COLUMNS_WITH_HEADLINE\)/);
  assert.match(source, /\.\.\.\(headline \? \{ headline \} : \{\}\)/);
});

test("Analytics — config(send_page_view:false) 는 if (!w.gtag) 가드 밖에서 한 번 부른다", () => {
  const source = fs.readFileSync(path.join(__dirname, "../components/Analytics.tsx"), "utf8");
  const guard = /if \(!w\.gtag\) \{([\s\S]*?)\n    \}/.exec(source);
  assert.ok(guard, "if (!w.gtag) 블록을 찾지 못했다");
  assert.equal(/w\.gtag\("config"/.test(guard[1]), false, "config 가 가드 안에 있으면 gtag.js 가 먼저 로드될 때 건너뛴다");
  assert.match(source, /if \(configuredId !== gaId\) \{/);
  assert.match(source, /w\.gtag\("config", gaId, \{ send_page_view: false \}\);/);
});
