// lib/calc-result.ts · lib/calc-param-route.ts — 계산기 조건별 결과 (node tests/calc-result.test.cjs)
//
// 2026-12-12 점검
//  - `/calculator/welfare` 기본 HTML 은 조건과 무관하게 서울·0년 = 1,300점이었다.
//    llms.txt 가 안내한 `?office=경기&years=12` 링크에서도 그 값이 인용됐다(오답 인용).
//  - 조건이 붙은 요청만 결과 화면(서버 계산)으로 보내고, 결과는 화면 계산기와 같은 함수로 계산한다.
const assert = require('node:assert/strict');
const { lib } = require('./_load-ts.cjs');

const R = lib('calc-result');
const W = lib('calc-welfare');
const route = lib('calc-param-route');

const base = {
  office: '서울',
  serviceYears: 0,
  spouse: false,
  dependents: 0,
  children: 0,
  hireMonth: null,
  fixedTerm: false,
  healthCheckup: false,
  insuranceOptOutPoints: 0,
};

// ── 라우팅: 계산기 파라미터가 붙은 주소만 결과 화면으로 ─────────────
assert.equal(
  route.resultPathFor('/calculator/welfare', '?office=경기&years=12&spouse=1&children=2'),
  '/calculator/welfare/result',
  'llms.txt 가 안내한 예시 주소',
);
assert.equal(route.resultPathFor('/calculator/welfare/', '?years=12'), '/calculator/welfare/result', '끝 슬래시');
assert.equal(route.resultPathFor('/calculator/welfare', ''), null, '파라미터가 없으면 정적 화면');
assert.equal(route.resultPathFor('/calculator/welfare', '?utm_source=blog'), null, '계산기와 무관한 파라미터는 무시');
assert.equal(route.resultPathFor('/calculator/leave', '?hired=2019-03-01'), null, '결과 화면이 있는 계산기만');
assert.equal(route.resultPathFor('/post/abc', '?office=경기'), null, '계산기 주소가 아니면 그대로');

// ── 결과 문장: 화면 계산기와 같은 숫자 ────────────────────────────
const gyeonggi = R.welfareResultView(
  { ...base, office: '경기', serviceYears: 12, spouse: true, children: 2 },
  W.WELFARE_OFFICES,
);
const sameAsCalculator = W.calcWelfare(
  { ...base, office: '경기', serviceYears: 12, spouse: true, children: 2 },
  W.WELFARE_OFFICES,
);
assert.match(gyeonggi.headline, /경기도교육청/);
assert.match(gyeonggi.headline, new RegExp(W.formatPoints(sameAsCalculator.total).replace(/,/g, ',')));
assert.match(gyeonggi.headline, /입니다\.$/);
assert.equal(gyeonggi.conditions.find((row) => row.label === '근속연수').value, '12년');
assert.equal(gyeonggi.conditions.find((row) => row.label === '배우자').value, '있음');
assert.equal(gyeonggi.conditions.find((row) => row.label === '자녀').value, '2명');
// 조건이 다르면 결과도 달라야 한다 — 예전에는 두 주소의 HTML 이 같은 md5 였다
const seoul = R.welfareResultView({ ...base, office: '서울' }, W.WELFARE_OFFICES);
assert.notEqual(gyeonggi.headline, seoul.headline);

// 확인하지 못한 교육청은 참고값이라고 밝힌다
const busan = R.welfareResultView({ ...base, office: '부산', serviceYears: 5 }, W.WELFARE_OFFICES);
assert.match(busan.headline, /참고값/);
assert.equal(busan.conditions.find((row) => row.label === '교육청').value, '부산교육청 (참고값)');

// 계산 내역: 기본·근속·가족·합계
const labels = gyeonggi.breakdown.map((row) => row.label);
assert.deepEqual(labels.slice(0, 3), ['기본복지점수', '근속점수', '가족점수']);
assert.equal(labels[labels.length - 1], '합계');
assert.match(gyeonggi.note, /1점 = 1,000원/);

// 기간제 + 연내 발령이면 월할 계산이 내역에 들어간다
const prorated = R.welfareResultView(
  { ...base, office: '경기', serviceYears: 3, hireMonth: 3, fixedTerm: true, contractMonths: 6 },
  W.WELFARE_OFFICES,
);
assert.ok(prorated.breakdown.some((row) => row.label === '월할 계산'), '월할 계산 줄이 있다');
assert.equal(prorated.conditions.find((row) => row.label === '신분').value, '기간제·교육공무직 (계약 6개월)');

console.log('calc-result: ok');
