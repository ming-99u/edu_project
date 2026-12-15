// lib/db.ts — 검색 대상 칸 (2026-12-15)
//
// 2026-12-15 점검: 교원모아 "연가" 검색이 0건이었다. 관련 지침 글은 사이트에 있는데
// '연가'라는 낱말이 제목·요약·대상에 없고 본문(body_text)에만 있어서 검색에 걸리지 않았다
// ("휴가"는 8건). 본문 칸을 검색 대상에 넣는다 — where 조건에만 쓰고 select 하지 않으므로
// 전송량(egress)은 그대로다.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../lib/db.ts'), 'utf8');
const fields = /const SEARCH_FIELDS = \[([\s\S]*?)\];/.exec(source);
assert.ok(fields, 'SEARCH_FIELDS 를 찾지 못했다');
const names = fields[1]
  .split(',')
  .map((line) => line.trim().replace(/^["']|["']$/g, ''))
  .filter(Boolean);

assert.ok(names.includes('body_text'), '본문(body_text)이 검색 대상에 없다 — "연가"·"육아시간"이 0건이 된다');
for (const column of ['name', 'summary', 'target', 'category', 'region', 'district', 'apply_method']) {
  assert.ok(names.includes(column), `검색 칸 ${column} 이 빠졌다`);
}
// hashtags 는 text[] 라 ilike 가 되지 않는다 — 넣으면 검색이 400 으로 깨진다
assert.equal(names.includes('hashtags'), false, 'hashtags(text[])는 ilike 검색 대상이 아니다');
// 본문은 조건에만 쓴다 — select 하면 목록 응답이 본문 전문으로 불어난다
assert.equal(/PROGRAM_LIST_COLUMNS\s*=([\s\S]*?);/.exec(source)[1].includes('body_text'), false, '목록 조회가 body_text 를 select 한다');

console.log('db-search-fields: ok');
