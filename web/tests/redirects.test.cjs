// lib/redirects.ts — 옛 주소 정리 (node tests/redirects.test.cjs)
//
// 2026-12-11 점검: `/search?q=…` 로 들어오는 옛 링크·검색 결과·에이전트 호출이 404 였다.
// 복지모아는 이미 `/?q=` 로 301 하고 있어, 같은 규칙을 교원모아에도 둔다.
const assert = require('node:assert/strict');
const { lib } = require('./_load-ts.cjs');

const R = lib('redirects');

assert.equal(R.searchRedirectPath('?q=연가'), '/?q=%EC%97%B0%EA%B0%80');
assert.equal(R.searchRedirectPath('?q='), '/', '검색어가 없으면 홈으로');
assert.equal(R.searchRedirectPath(''), '/');
assert.equal(R.searchRedirectPath('?page=2&q=육아시간'), '/?q=%EC%9C%A1%EC%95%84%EC%8B%9C%EA%B0%84', 'q 만 넘긴다');
assert.equal(R.searchRedirectPath('?q=%20%20'), '/', '공백만 있으면 홈');

console.log('redirects: ok');
