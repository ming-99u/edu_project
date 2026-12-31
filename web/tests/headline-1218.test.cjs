// 2026-12-18 점검 — 제목 꼬리표 중복 생략, 함정 80자 잘림 제거, /api/stats 를 목록과 같은 기준으로.
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

function load(file) {
  const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib', file), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;
  const mod = { exports: {} };
  const req = (id) => (id.startsWith('./') ? load(id.slice(2) + '.ts') : require(id));
  new Function('exports', 'require', 'module', code)(mod.exports, req, mod);
  return mod.exports;
}

const seo = load('seo.ts');
const blocks = load('detail-blocks.ts');

// ── 제목 — headline 이 이미 기간·금액을 담으면 꼬리표·연도를 붙이지 않는다 ───────────────
const headlines = [
  '대동중 2027학년도 기간제교사 9과목 채용 — 2027.3.1.~2028.2.29., 12.22. 16:00 마감',
  '금성고 기간제교원 일반사회·화학 2명 — 2027.3.1.~2028.2.29., 12.22. 12:00 마감',
  '부산개성중 자유학기 개인위탁 강사 6명 — 시간당 30,000원, 12.22. 접수 마감',
  '대양고 배움터지킴이 자원봉사자 2명 — 2027.3.~2028.2., 12.23. 16:00 마감',
  '부산혜성학교 돌봄전담사 2명 — 시급 12,380원, 12.23. 12:00 마감',
];
for (const headline of headlines) {
  const title = seo.programTitle(headline, '2026-12-18', '프로그램/서비스(서비스) / 년', 'notice');
  assert.equal(title, headline, `꼬리표 없이 headline 그대로: ${title}`);
  assert.ok(title.length <= 70, `제목이 70자 이하: ${title.length}자 — ${title}`);
}
// 기간·금액이 없는 제목은 예전처럼 꼬리표를 붙인다 (자료형 연도만 있는 제목 포함)
assert.equal(
  seo.programTitle('2026년 공무원 맞춤형복지제도 운영계획', '2026-03-31'),
  '2026년 공무원 맞춤형복지제도 운영계획 개정 내용·적용 기준',
);
assert.equal(
  seo.programTitle('맞춤형복지 시스템 매뉴얼', '2026-03-10', '프로그램/서비스(서비스) / 년'),
  '맞춤형복지 시스템 매뉴얼 개정 내용·적용 기준 (2026)',
);

// ── 함정 — 80자에서 중간에 자르지 않는다 ────────────────────────────────────
const long = '대체휴일과 겹치면 마감이 다음 날로 미뤄지지만 실제 마감은 12.23. 12:00이고 서류는 12.24.까지이므로 공고문과 게시판 본문을 함께 확인해야 합니다';
assert.ok(long.length > 80);
const parsed = blocks.parsePitfalls([long]);
assert.equal(parsed.length, 1);
assert.equal(parsed[0].title, long, '80자에서 잘리지 않고 문장 끝까지 보인다');
assert.ok(!parsed[0].title.includes('…'));
const resolved = blocks.resolveDetailBlocks({ pitfalls: [long] }, null);
assert.equal(resolved.pitfalls[0].title, long);
// 개체 함정은 그대로 (제목 80, 설명 220)
const obj = blocks.parsePitfalls([{ title: '마감 착각', detail: '실제 마감은 12.23. 12:00' }]);
assert.equal(obj[0].title, '마감 착각');
assert.equal(obj[0].detail, '실제 마감은 12.23. 12:00');

// ── /api/stats — 목록과 같은 조건(VISIBLE_STATUS + openEndFilter + isPastEnd)으로 센다 ──
const db = fs.readFileSync(path.join(__dirname, '../lib/db.ts'), 'utf8');
const start = db.indexOf('export async function fetchProgramStats');
assert.ok(start >= 0);
const fn = db.slice(start, db.indexOf('\n}\n', start) + 3);
assert.ok(!fn.includes('.rpc("edu_program_stats")'), 'status 만 세는 RPC 를 쓰지 않는다');
assert.match(fn, /\.in\("status", VISIBLE_STATUS\)/);
assert.match(fn, /\.or\(openEndFilter\(today\)\)/);
// 2026-12-31: 행 단위 isPastEndFor(자료형의 청구 마감 예외 포함) — 제목(name)을 함께 읽는다
assert.match(fn, /isPastEndFor\(row\)/);
assert.match(fn, /\.select\("name,category,region,apply_end,deadline"\)/);

console.log('headline-1218: ok');
