// lib/reviews.ts — 화면에 붙는 순수 함수 (node tests/reviews.test.cjs)
//
// 지키려는 것
//  1) 주제 코드 → 화면 이름이 pipeline/reviews.py 의 주제와 어긋나지 않는다
//  2) 카드 미리보기는 문장 중간에서 끊지 않는다 (말이 되게 자른다)
//  3) "공개된 교직원 글을 다시 쓴 팁" 안내 문구에 출처·블로그 같은 말이 없다
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

// lib/reviews.ts 는 supabase 를 import 하므로, 순수 함수만 떼어 실행한다.
// (transpile 후 require 를 가짜로 바꿔 DB import 를 막는다)
const source = fs.readFileSync(path.join(__dirname, '../lib/reviews.ts'), 'utf8');
const code = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText;
const m = { exports: {} };
// reviews.ts 가 쓰는 lib/community-links.ts 도 같은 방식으로 만들에 넘긴다(import type 만 있어 DB 가 없다)
const linksMod = { exports: {} };
new Function('exports', 'require', 'module', ts.transpileModule(
  fs.readFileSync(path.join(__dirname, '../lib/community-links.ts'), 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } },
).outputText)(linksMod.exports, require, linksMod);
new Function('exports', 'require', 'module', code)(m.exports, (name) => {
  if (name === './supabase') {
    return { publicDb: () => { throw new Error('DB 를 부르면 안 된다'); }, PUBLIC_REVALIDATE: 1800, REVIEW_REVALIDATE: 300 };
  }
  if (name === './community-links') return linksMod.exports;
  if (name === './program-status') return require('./_load-ts.cjs').lib('program-status');
  return require(name);
}, m);
const R = m.exports;

// ── 주제 이름 ───────────────────────────────────────────────
assert.equal(R.reviewTopicLabel('welfare-points'), '맞춤형복지 점수');
assert.equal(R.reviewTopicLabel('group-insurance'), '단체보험');
assert.equal(R.reviewTopicLabel('long-service-leave'), '장기재직휴가');
assert.equal(R.reviewTopicLabel('study-leave'), '학습휴가');
assert.equal(R.reviewTopicLabel('annual-leave'), '연가');
assert.equal(R.reviewTopicLabel('childcare-hours'), '육아시간');
assert.equal(R.reviewTopicLabel('fixed-term'), '기간제교원');
assert.equal(R.reviewTopicLabel('unknown-code'), '현장 팁', '모르는 주제는 기본 이름');
assert.equal(R.reviewTopicLabel(null), '현장 팁');

// ── 미리보기 ────────────────────────────────────────────────
const long = '작년 3월에 맞춤형복지 신청 안내를 받았어요. 포털에서 복지점수를 확인했더니 1,050점이었고, 배우자와 아이 둘을 등록하니 250점이 더 붙었어요. 자율항목은 12월 15일까지 써야 해서 급하게 온누리상품권으로 결제했어요.';
const cut = R.tipExcerpt(long, 80);
assert.ok(cut.length <= 82, `80자 근처로 잘린다 (${cut.length})`);
assert.ok(cut.endsWith('…'), '잘렸으면 말줄임표');
assert.ok(!/\s$/.test(cut.replace('…', '')), '공백으로 끝나지 않는다: ' + cut);
assert.ok(!/[가-힣]$/.test(cut.slice(0, -1)) || cut.endsWith('…'), '말줄임표가 붙는다');
assert.equal(R.tipExcerpt('짧은 팁이에요.', 80), '짧은 팁이에요.');
assert.equal(R.tipExcerpt('  여러   칸   공백  ', 80), '여러 칸 공백');

// ── 안내 문구 ───────────────────────────────────────────────
assert.ok(R.FIELD_TIPS_NOTE.includes('다시 쓴 팁'));
for (const word of ['블로그', '출처', '요약', '네이버', 'http']) {
  assert.ok(!R.FIELD_TIPS_NOTE.includes(word), `안내 문구에 '${word}' 가 없어야 한다`);
}

// ── 주제 팁 → 계산기 링크 (2026-12-26) ────────────────────────
assert.deepEqual(R.topicCalculator('childcare-hours'), { href: '/calculator/childcare-time', label: '육아시간 계산기' });
assert.deepEqual(R.topicCalculator('welfare-points'), { href: '/calculator/welfare', label: '맞춤형복지 점수 계산기' });
assert.deepEqual(R.topicCalculator('annual-leave'), { href: '/calculator/leave', label: '연가 일수 계산기' });
assert.equal(R.topicCalculator('group-insurance'), null, '계산기가 없는 주제는 링크를 붙이지 않는다');
assert.equal(R.topicCalculator(null), null);

console.log('reviews: ok');
