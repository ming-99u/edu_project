// lib/db.ts — 신청기간 컬럼명이 edu_programs 스키마(apply_start·apply_end)와 같은지 본다.
//
// 2026-12-03 라이브: db.ts 가 없는 컬럼(application_end)을 select·order 하던 탓에
// PostgREST 가 42703(column does not exist)으로 거절해, /admin 공개 사업이 0건,
// 마감 임박·찜·계산기 관련 자료 목록이 비어 보였다. 컬럼명이 다시 어긋나면 여기서 걸린다.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../lib/db.ts'), 'utf8');
// 주석은 뺀 코드만 본다 — "예전에는 application_end 였다" 같은 설명은 걸리지 않게.
const code = source
  .split('\n')
  .filter((line) => !line.trim().startsWith('//') && !line.trim().startsWith('*') && !line.trim().startsWith('/*'))
  .join('\n');

assert.equal(code.includes('application_end'), false, 'edu_programs 에 없는 application_end 를 조회한다');
assert.equal(code.includes('application_start'), false, 'edu_programs 에 없는 application_start 를 조회한다');

// 25곳에서 조회하던 자리 — 핵심 조회가 남아 있는지 대표적으로 확인한다.
assert.ok(code.includes('.order("apply_end"'), '마감 임박순 정렬이 apply_end 를 쓰지 않는다');
assert.ok(code.includes('apply_end,apply_start'), '허브 조회 컬럼에 신청기간이 빠졌다');
// 2026-12-31: /admin 집계도 행 단위 마감 판정(isPastEndFor)에 제목이 필요해 name 을 함께 읽는다
assert.ok(
  code.includes('select("name,category,summary,guide,apply_end,deadline")'),
  '/admin 집계가 apply_end 를 조회하지 않는다',
);
assert.ok(code.includes('programs:edu_programs(${PROGRAM_LIST_COLUMNS},apply_end)'), '찜 목록 조회가 apply_end 를 쓰지 않는다');

console.log('db-apply-columns: ok');
