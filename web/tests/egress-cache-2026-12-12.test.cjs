// 2026-12-12 — Supabase 전송량(Egress) 줄이기: 같은 SQL 을 여러 쪽이 나눠 쓰고, 공개 읽기를 엣지에 담는다.
//
// 왜
//  · 공개 읽기(publicDb)는 Next Data Cache 에 다음 배포까지 담긴다. 그런데 **SQL 문자열이 다르면 다른 항목**이라,
//    상세 페이지마다 `.neq("slug", 지금 글)` 로 같은 교육청 자료 80행을 다시 읽으면 상세 쪽 수만큼 새로 받아 왔다.
//  · sitemap.xml·rss.xml·llms.txt 와 공개 API 는 HTML 이 아니라서 엣지에 담기지 않아, 크롤러 요청마다
//    Worker → R2 → (캐시가 비면) Supabase 로 갔다.
//
// 여기서는 그 두 가지가 다시 느슨해지지 않는지 본다(화면 결과는 예전과 같아야 한다).
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const web = path.join(__dirname, '..');
const read = (p) => fs.readFileSync(path.join(web, p), 'utf8');

// ── 1) 같은 교육청 자료 조회는 상세 쪽과 무관한 한 벌이어야 한다 ──────────────
const db = read('lib/db.ts');
const sameRegion = /export async function listSameRegionPrograms[\s\S]*?\n}/.exec(db);
assert.ok(sameRegion, 'listSameRegionPrograms 를 찾지 못했다');
assert.doesNotMatch(sameRegion[0], /\.neq\("slug"/, '같은 교육청 조회에 지금 글 빼기를 다시 넣으면 쪽마다 SQL 이 달라져 Data Cache 를 못 나눠 쓴다');
assert.match(sameRegion[0], /r\.slug !== excludeSlug/, '지금 글 제외는 받아 온 뒤에 한다');
// 추천(점수식)도 같은 이유로 글과 무관한 한 벌이다 — 다시 글별 조건이 붙지 않게
const recommend = /export async function recommendPrograms[\s\S]*?\n}/.exec(db);
assert.ok(recommend, 'recommendPrograms 를 찾지 못했다');
assert.doesNotMatch(recommend[0], /\.neq\("slug"/, '추천 후보 조회에도 글별 조건을 넣지 않는다');

// ── 2) 엣지 캐시 — 공개 파일·공개 API 만, 개인 경로는 절대 아니다 ─────────────
const edge = read('edge-cache.mjs');
assert.match(edge, /PUBLIC_FILES[\s\S]{0,200}sitemap\\\.xml/, 'sitemap.xml 을 엣지에 담는다');
assert.match(edge, /PUBLIC_FILES[\s\S]{0,300}llms\\\.txt/, 'llms.txt 도 담는다');
assert.match(edge, /PUBLIC_APIS[\s\S]{0,200}api\\\/programs/, '공개 목록 API 를 담는다');
assert.match(edge, /PUBLIC_APIS[\s\S]{0,400}api\\\/post\\\/related/, '상세 하단(관련 자료) API 를 담는다');
const apis = /const PUBLIC_APIS[\s\S]*?\];/.exec(edge);
assert.ok(apis, 'PUBLIC_APIS 목록을 찾지 못했다');
for (const forbidden of ['auth', 'community', 'account', 'bookmarks', 'admin']) {
  assert.equal(apis[0].includes(forbidden), false, `세션이 걸린 /api/${forbidden} 는 엣지 캐시 대상이 아니다`);
}
assert.match(edge, /application\/json/, 'API 응답(JSON)을 담는다');
assert.match(edge, /no-store/, 'no-store 응답(개인·오류)은 담지 않는다');
// 조건(?cat=·?slug=)과 출처(Origin)마다 다른 항목이어야 한다 — 남의 조건 응답을 받으면 안 된다
assert.match(edge, /kind === "api" \?/, 'API 는 조건·출처를 캐시 키에 넣는다');
assert.match(edge, /__origin|origin=/, 'API 캐시 키에 출처를 넣는다');

// ── 3) 사이트맵·목록 API 캐시 헤더는 하루(재배포 주기) ────────────────────────
const sitemap = read('app/api/sitemap/route.ts');
assert.match(sitemap, /s-maxage=86400/, '사이트맵은 하루 캐시(예전 15분)');
const programs = read('app/api/programs/route.ts');
assert.match(programs, /s-maxage=3600/, '목록 API 는 한 시간 캐시(예전 5분)');

console.log('egress-cache-2026-12-12: ok');
