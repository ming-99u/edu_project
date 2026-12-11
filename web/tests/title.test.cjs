// lib/site.ts tidyTitle — 제목에 섞인 파일명 밑줄 정리 (node tests/title.test.cjs)
//
// 2026-12-11 점검: `부산항공고등학교 공무원결원대체(시설관리실무사_기간제) 채용` 처럼
// 첨부 파일명이 제목에 붙은 글이 H1·목록·RSS 에 밑줄 그대로 나갔다.
const assert = require('node:assert/strict');
const { lib } = require('./_load-ts.cjs');

const { tidyTitle } = lib('site');

assert.equal(
  tidyTitle('부산항공고등학교 공무원결원대체(시설관리실무사_기간제) 채용'),
  '부산항공고등학교 공무원결원대체(시설관리실무사 기간제) 채용',
);
assert.equal(tidyTitle('2026_맞춤형복지_운영계획'), '2026 맞춤형복지 운영계획');
assert.equal(tidyTitle('_앞 밑줄'), '앞 밑줄');
assert.equal(tidyTitle('뒤 밑줄_'), '뒤 밑줄');
assert.equal(tidyTitle('a_b 코드'), 'a_b 코드', '영문 코드의 밑줄은 그대로');
assert.equal(tidyTitle('2026년  기간제   채용'), '2026년 기간제 채용', '중복 공백도 정리');
assert.equal(tidyTitle(null), '');
assert.equal(tidyTitle(''), '');

console.log('title: ok');
