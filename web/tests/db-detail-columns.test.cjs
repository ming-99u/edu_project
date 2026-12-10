// lib/db.ts — edu_programs 를 `*` 로 읽지 않는다.
//
// 2026-12-08: 첨부 전문을 자르지 않고 attachment_text 에 저장한다(글당 최대 수십만 자).
// 화면은 그 칸을 쓰지 않으므로, `*` 로 읽으면 상세 페이지마다 전문이 딸려 와 응답만 커진다.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../lib/db.ts'), 'utf8');
const code = source
  .split('\n')
  .filter((line) => !line.trim().startsWith('//') && !line.trim().startsWith('*') && !line.trim().startsWith('/*'))
  .join('\n');

// from("edu_programs") 바로 뒤의 select 가 "*" 인 곳이 없어야 한다
assert.equal(/from\("edu_programs"\)\s*\.select\("\*"\)/.test(code), false, 'edu_programs 를 select("*") 로 읽는다');
assert.equal(code.includes('attachment_text'), false, '화면 조회에 첨부 전문(attachment_text)이 들어 있다');
assert.ok(code.includes('.select(PROGRAM_DETAIL_COLUMNS)'), '상세 조회가 칸 목록을 쓰지 않는다');

// 상세 화면이 쓰는 칸은 남아 있어야 한다
const columns = /PROGRAM_DETAIL_COLUMNS =([\s\S]*?);/.exec(code)[1].replace(/["+\s]/g, '').split(',');
for (const column of ['id', 'slug', 'name', 'content_html', 'guide', 'summary', 'status', 'apply_end', 'deadline', 'source', 'contact', 'pitfalls', 'documents', 'deleted_at']) {
  assert.ok(columns.includes(column), `상세 조회 칸에 ${column} 이 빠졌다`);
}

console.log('db-detail-columns: ok');
