// lib/calc-welfare.ts — 교직원 맞춤형복지 점수 계산 (node tests/calc-welfare.test.cjs)
//
// 지키려는 것
//  1) 확인한 교육청(서울·경기)의 지침 값과 한 칸도 어긋나지 않는다
//  2) 확인하지 못한 교육청은 국가 기준 참고값이며 verified=false 로 표시된다 (지어낸 값을 확인된 것처럼 보이지 않게)
//  3) 월할 계산은 기본·근속·가족에만, 신규·저경력·건강검진은 전액 (지침의 "월할 미계산")
//  4) 가족 점수 상한 — 배우자 포함 4인, 자녀는 인원수와 관계없이 모두
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib/calc-welfare.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText;
const m = { exports: {} };
new Function('exports', 'require', 'module', code)(m.exports, require, m);
const W = m.exports;

// ── 교육청 목록 ──────────────────────────────────────────────
assert.equal(W.WELFARE_OFFICES.length, 17, '17개 시·도교육청이 모두 있어야 한다');
assert.deepEqual(
  W.WELFARE_OFFICES.map((o) => o.code),
  ['서울', '경기', '인천', '부산', '대구', '광주', '대전', '울산', '세종', '강원', '충북', '충남', '전북', '전남', '경북', '경남', '제주'],
);
const seoul = W.officeRule('서울');
const gyeonggi = W.officeRule('경기');
const incheon = W.officeRule('인천');
assert.equal(seoul.verified, true);
assert.equal(gyeonggi.verified, true);
assert.equal(incheon.verified, false, '확인하지 못한 교육청은 verified=false');

// ── 지침 값 (서울 2026) ─────────────────────────────────────
assert.equal(seoul.base, 1100, '서울 기본 1,100점');
assert.deepEqual(seoul.seniority, { flatYears: 10, flat: 100, perYearAfter: 10, max: 350 });
assert.deepEqual(seoul.family, { spouse: 200, ascendant: 100, child1: 100, child2: 200, child3plus: 300, maxDependents: 4 });
assert.equal(seoul.extra.newHire, 50);
assert.equal(seoul.extra.health, 200);

// ── 지침 값 (경기 2026) ─────────────────────────────────────
assert.equal(gyeonggi.base, 1050, '경기 기본 1,050점');
assert.deepEqual(gyeonggi.seniority, { flatYears: 10, flat: 100, perYearAfter: 10, max: 300 });
assert.deepEqual(gyeonggi.family, { spouse: 100, ascendant: 50, child1: 50, child2: 100, child3plus: 200, maxDependents: 4 });
assert.equal(gyeonggi.extra.lowCareer[1], 1000);
assert.equal(gyeonggi.extra.lowCareer[5], 200);

// ── 근속 점수 ───────────────────────────────────────────────
assert.equal(W.seniorityScore(seoul.seniority, 0), 100);
assert.equal(W.seniorityScore(seoul.seniority, 10), 100);
assert.equal(W.seniorityScore(seoul.seniority, 11), 110);
assert.equal(W.seniorityScore(seoul.seniority, 35), 350);
assert.equal(W.seniorityScore(seoul.seniority, 40), 350, '상한 350 을 넘지 않는다');
assert.equal(W.seniorityScore(gyeonggi.seniority, 31), 300, '경기 상한 300');
assert.equal(W.seniorityScore(W.NATIONAL_RULE.seniority, 0), 0);
assert.equal(W.seniorityScore(W.NATIONAL_RULE.seniority, 12), 120);
assert.equal(W.seniorityScore(W.NATIONAL_RULE.seniority, 40), 300);
assert.equal(W.seniorityScore(null, 12), 0, '산식이 없으면 0 — 지어내지 않는다');

// ── 가족 점수 ───────────────────────────────────────────────
assert.equal(W.familyScore(seoul.family, { spouse: true, dependents: 0, children: 0 }), 200);
assert.equal(W.familyScore(seoul.family, { spouse: true, dependents: 2, children: 0 }), 400);
assert.equal(W.familyScore(seoul.family, { spouse: true, dependents: 0, children: 3 }), 200 + 100 + 200 + 300);
assert.equal(W.familyScore(seoul.family, { spouse: true, dependents: 5, children: 0 }), 200 + 300, '배우자 포함 4인 상한');
assert.equal(W.familyScore(seoul.family, { spouse: false, dependents: 5, children: 4 }), 400 + 100 + 200 + 300 + 300, '자녀는 상한에 걸리지 않는다');
assert.equal(W.familyScore(gyeonggi.family, { spouse: true, dependents: 1, children: 2 }), 100 + 50 + 50 + 100);

// ── 총점 (월할 없음) ────────────────────────────────────────
const full = W.calcWelfare({ office: '서울', serviceYears: 12, spouse: true, dependents: 0, children: 2, hireMonth: null, fixedTerm: false });
assert.equal(full.base, 1100);
assert.equal(full.seniority, 120);
assert.equal(full.family, 500);
assert.equal(full.months, 12);
assert.equal(full.total, 1720);
assert.equal(full.won, 1720 * 1000);

// ── 월할 (3월 발령 → 10개월) ────────────────────────────────
const partial = W.calcWelfare({ office: '서울', serviceYears: 0, spouse: false, dependents: 0, children: 0, hireMonth: 3, fixedTerm: true, contractMonths: 10 });
assert.equal(partial.months, 10);
assert.equal(partial.base, 1100);
// 기본 1,100 + 근속 100 = 1,200 → × 10/12 = 1,000
assert.equal(partial.total, 1000 + 50 + 100, '월할은 기본·근속·가족에만, 신규 50·저경력 100 은 전액');
assert.deepEqual(partial.notProrated, ['신규임용 축하', '저경력 1년차']);

// ── 기간제 계약 6개월 ───────────────────────────────────────
const contract = W.calcWelfare({ office: '경기', serviceYears: 0, spouse: false, dependents: 0, children: 0, hireMonth: 3, fixedTerm: true, contractMonths: 6 });
assert.equal(contract.months, 6);
// (1,050 + 100 + 0) × 6/12 = 575
assert.equal(contract.total, 575 + 1000, '경기 1년차 저경력 1,000점은 전액');

// ── 건강검진 (격년) ─────────────────────────────────────────
const checkup = W.calcWelfare({ office: '경기', serviceYears: 15, spouse: false, dependents: 0, children: 0, hireMonth: null, fixedTerm: false, healthCheckup: true });
assert.equal(checkup.extra, 200);
assert.equal(checkup.total, 1050 + 150 + 200);

// ── 단체보험 면제 ───────────────────────────────────────────
const optOut = W.calcWelfare({ office: '서울', serviceYears: 5, spouse: false, dependents: 0, children: 0, hireMonth: null, fixedTerm: false, insuranceOptOutPoints: 72 });
assert.equal(optOut.optOut, 72);

// ── 표기 ────────────────────────────────────────────────────
assert.equal(W.formatPoints(1720), '1,720점');
assert.equal(W.formatPoints(1000 / 3), '333.33점');
assert.equal(W.formatWon(1720), '172만원');
assert.equal(W.formatWon(1000), '100만원');
assert.equal(W.formatWon(12.5), '1만 2,500원');
assert.equal(W.formatWon(0.5), '500원');

console.log('calc-welfare: ok');
