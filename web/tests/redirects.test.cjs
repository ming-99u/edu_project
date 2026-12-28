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

// 2026-12-28: 한글 분야 이름 주소 → 영문 슬러그 301 (next.config.js redirects)
// 12-22~25 통합 점검 스크립트가 `/category/기간제·공무직`·`/category/연수·자격` 으로 들어가 404(GA4 노이즈)가 났다.
const path = require('node:path');
const nextConfig = require(path.join(__dirname, '..', 'next.config.js'));
nextConfig
  .redirects()
  .then((list) => {
    const expected = {
      '기간제·공무직': 'contract',
      '연수·자격': 'training',
      '맞춤형복지': 'welfare',
      '복무·휴가': 'leave',
      '수당·급여': 'pay',
      '제휴·생활': 'partner',
    };
    for (const [label, slug] of Object.entries(expected)) {
      const hit = list.find((r) => r.source === `/category/${encodeURIComponent(label)}`);
      assert.ok(hit, `한글 분야 주소 리다이렉트가 있다: ${label}`);
      assert.equal(hit.destination, `/category/${slug}`, `${label} → ${slug}`);
      assert.equal(hit.statusCode, 301, '301 영구 이동');
    }
    assert.ok(list.some((r) => r.source === '/og' && r.destination === '/og-default.png'), '기존 /og 리다이렉트 유지');
    assert.equal(list.filter((r) => r.source.startsWith('/category/')).length, 6, '분야 6개');
    console.log('redirects: ok');
  })
  .catch((error) => {
    console.error(error);
    process.exit(1);
  });
