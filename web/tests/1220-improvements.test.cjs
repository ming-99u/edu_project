// 2026-12-20 점검 — 페이지네이션 안정 정렬 · /admin 기준·수집 기록 · /open 검색 · /latest 경량화 · 1186920 고용주
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { lib } = require('./_load-ts.cjs');

const read = (rel) => fs.readFileSync(path.join(__dirname, '..', rel), 'utf8');

// ── 1) 목록 페이지네이션 — 마지막 정렬 키 id, pageSize+1 조회 ──────────────────
const db = read('lib/db.ts');
const orderedFn = /const ordered = [\s\S]*?\n  \};/.exec(db);
assert.ok(orderedFn, 'ordered() 를 찾지 못했다');
const orderedSrc = orderedFn[0];
assert.ok((orderedSrc.match(/\.order\("id", \{ ascending: true \}\)/g) || []).length >= 4, '모든 정렬 키에 id tie-breaker 가 붙어야 한다');
assert.ok(orderedSrc.includes('.order("apply_end", { ascending: true, nullsFirst: false })'), '마감임박순 정렬은 유지한다');
assert.match(db, /const want = pageSize \+ 1;/);
assert.match(db, /\.range\(from, from \+ want - 1\)/);

// ── 2) /admin — 라이브와 같은 필터, edu_collect_runs, source_status ──────────
const adminFn = db.slice(db.indexOf('export async function getAdminOverview'), db.indexOf('\n}\n', db.indexOf('export async function getAdminOverview')) + 3);
assert.ok(!db.includes('edu_program_staging'), '옛 staging 테이블을 더 이상 읽지 않는다');
assert.ok(!db.includes('edu_sync_state'), '옛 sync_state 테이블을 더 이상 읽지 않는다');
assert.match(adminFn, /\.from\("edu_collect_runs"\)/);
assert.match(adminFn, /\.from\("edu_source_status"\)/);
assert.match(adminFn, /\.or\(openEndFilter\(today\)\)/);
// 2026-12-31: 라이브 필터가 행 단위 isPastEndFor(자료형의 청구 마감 예외 포함)로 바뀌었다
assert.match(adminFn, /isPastEndFor\(r\)/);
assert.match(db, /export async function listSourceStatus/);

const adminPage = read('app/admin/page.tsx');
assert.ok(!adminPage.includes('gov-daily'), '복지모아에서 복사된 gov-daily 문구가 남아 있다');
assert.ok(!adminPage.includes('make env-cf'), '죽은 CF 토큰 안내 문구가 남아 있다');
assert.match(adminPage, /cf\.reason === "not_configured"\) return null/);
assert.ok(adminPage.includes('edu_collect_runs'));
assert.ok(adminPage.includes('sourceStatus'));
assert.ok(adminPage.includes('collectRuns'));

// ── 3) /api/stats — source_status 노출 ───────────────────────────────────────
const statsRoute = read('app/api/stats/route.ts');
assert.match(statsRoute, /listSourceStatus/);
assert.match(statsRoute, /source_status:/);

// ── 4) /open 검색창 · /latest 카드 상한 ───────────────────────────────────────
// 2026-12-29: /open 화면 본문이 OpenClient.tsx 로 옮겨졌다(?cat= 필터를 브라우저에서 읽으려고) — 검색창도 그쪽에 있다
const openPage = read('app/open/page.tsx') + '\n' + read('app/open/OpenClient.tsx');
assert.match(openPage, /import OpenSearch from "@\/components\/OpenSearch";/);
assert.match(openPage, /<OpenSearch \/>/);
const openSearch = read('components/OpenSearch.tsx');
assert.match(openSearch, /action="\/"/);
assert.match(openSearch, /name="q"/);
assert.match(openSearch, /name="sort" value="deadline"/);

const latestPage = read('app/latest/page.tsx');
assert.match(latestPage, /const FIRST = 12;/);
assert.match(latestPage, /const closingShown = closing\.slice\(0, FIRST\);/);
assert.match(latestPage, /const freshShown = fresh\.slice\(0, FIRST\);/);
assert.match(latestPage, /closingShown\.map/);
assert.match(latestPage, /freshShown\.map/);

// ── 5) 1186920 고용주 — 부산광역시교육청 → 부산광역시교육청학생예술문화회관 ─────
const J = lib('job-posting');
const body = '<p>부산광역시교육청학생예술문화회관 놀이마루가 2027년 주차장 차량 관리를 맡을 자원봉사자 1명을 모집합니다.</p>';
assert.equal(
  J.hiringOrgName('2027년 놀이마루 주차관리 자원봉사자 모집', body, '부산광역시교육청'),
  '부산광역시교육청학생예술문화회관',
  '문화회관 같은 기관 접미사가 붙은 긴 이름을 고용주로 쓴다',
);
assert.equal(J.hiringOrgName('2027년 부산체육고등학교 수영장 안내원, 안전요원'), '부산체육고등학교');
assert.equal(J.hiringOrgName('2027년 북부교육지원청 시설관리실무사 채용'), '북부교육지원청');
const ld = J.jobPostingJsonLd(
  {
    title: '2027년 놀이마루 주차관리 자원봉사자 모집',
    headline: '놀이마루 주차관리 자원봉사자 1명 — 무보수, 12.26. 10:00 마감',
    sourceId: 'pen-job-1186920',
    region: '부산',
    organization: '부산광역시교육청',
    body,
    description: '부산광역시교육청학생예술문화회관 놀이마루가 2027년 주차장 차량 관리를 맡을 자원봉사자 1명을 모집합니다.',
    validThrough: '2026-12-26',
    datePosted: '2026-12-19T22:08:35+00:00',
    url: 'https://edu.mmooaa.com/post/pen-job-1186920',
    sourceCode: 'pen_job',
  },
  '2026-12-20',
);
assert.equal(ld.hiringOrganization.name, '부산광역시교육청학생예술문화회관');
assert.equal(ld.identifier.name, '부산광역시교육청학생예술문화회관');

console.log('1220-improvements: ok');
