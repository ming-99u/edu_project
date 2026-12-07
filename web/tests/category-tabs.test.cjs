// lib/category-tabs.ts — 홈·지역 허브의 분야 탭에서 0건 분야를 빼는지 (node tests/category-tabs.test.cjs)
const assert = require('node:assert/strict');
const { lib } = require('./_load-ts.cjs');

const { visibleCategoryTabs } = lib('category-tabs');
const { ALL_CATEGORIES } = lib('constants');

const names = (tabs) => tabs.map((t) => t.name);
const CATS = ALL_CATEGORIES.map((c) => c.name); // 전체 + 6개 분야
assert.equal(CATS.length, 7, '전체 + 6개 분야');

// 건수를 못 읽었으면(stats 없음) 예전처럼 모두 보여 준다
assert.deepEqual(names(visibleCategoryTabs(undefined)), CATS);
assert.deepEqual(names(visibleCategoryTabs(null)), CATS);

// 조회 실패는 빈 객체({})로 온다 — "0건"으로 오해해 탭을 지우지 않는다
assert.deepEqual(names(visibleCategoryTabs({})), CATS);

// 성공 응답은 0건 분야까지 6개 키를 채워 온다 — 0건 분야는 탭에서 뺀다
const counts = {
  '맞춤형복지': 6,
  '복무·휴가': 9,
  '수당·급여': 4,
  '연수·자격': 0,
  '기간제·공무직': 11,
  '제휴·생활': 0,
};
const visible = visibleCategoryTabs(counts);
assert.deepEqual(names(visible), ['전체', '맞춤형복지', '복무·휴가', '수당·급여', '기간제·공무직']);
assert.ok(!names(visible).includes('연수·자격'), '0건 분야(연수·자격)는 숨긴다');
assert.ok(!names(visible).includes('제휴·생활'), '0건 분야(제휴·생활)는 숨긴다');
assert.equal(visible[0].name, '전체', '전체 탭은 늘 맨 앞');
// 색·이름은 원래 탭 항목 그대로 (화면이 색을 쓴다)
assert.equal(visible[1].color, ALL_CATEGORIES[1].color);

// 지금 보고 있는 분야는 0건이어도 남긴다 — 주소로 바로 들어와 탭이 사라지면 길을 잃는다
assert.ok(names(visibleCategoryTabs(counts, '연수·자격')).includes('연수·자격'));

// 키가 아예 없는 분야(예전 모양 응답)도 0건으로 본다
assert.deepEqual(names(visibleCategoryTabs({ '맞춤형복지': 3 })), ['전체', '맞춤형복지']);

// 한 분야도 없으면 전체 탭만 남는다 (빈 지역 허브)
assert.deepEqual(names(visibleCategoryTabs({ '맞춤형복지': 0 })), ['전체']);

// 원본 목록은 건드리지 않는다
assert.equal(ALL_CATEGORIES.length, 7);

console.log('Category tab checks passed');
