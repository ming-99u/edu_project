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

// ── DB 기준값 덮어쓰기 (004_calc_rules.sql) ──────────────────
// 지키려는 것
//  1) 파이프라인이 지침에서 뽑은 값만 덮고, 안 뽑힌 칸은 코드 기본값을 그대로 쓴다
//  2) 범위 밖 숫자·형식 오류는 버린다 (계산기가 조용히 틀린 값을 보여 주지 않게)
//  3) 확인된 값으로 바뀌면 "확인 필요" 안내(note)를 지운다
{
  // 충북 공무원 지침(2026)에서 뽑은 값 — 코드 기본값(국가 기준 400점)을 덮는다
  const chungbuk = W.WELFARE_OFFICES.find((o) => o.code === '충북');
  assert.equal(chungbuk.verified, false, '기본값은 아직 참고값');
  const merged = W.applyOfficeRules(W.WELFARE_OFFICES, [
    {
      code: '충북',
      year: 2026,
      verified: true,
      payload: {
        base: 1000,
        seniority: { flatYears: 0, flat: 0, perYearAfter: 10, max: 300 },
        family: { spouse: 100, ascendant: 50, child1: 50, child2: 100, child3plus: 200, maxDependents: 4 },
        extra: { health: 200 },
        verified: true,
        year: 2026,
        basis: { label: '2026년 공무원 맞춤형복지제도 운영계획', url: 'https://cutis.cbe.go.kr/x' },
      },
    },
  ]);
  assert.equal(merged.length, 17, '교육청 17개는 그대로');
  assert.deepEqual(merged.map((o) => o.code), W.WELFARE_OFFICES.map((o) => o.code), '순서도 그대로');
  const cb = merged.find((o) => o.code === '충북');
  assert.equal(cb.base, 1000);
  assert.deepEqual(cb.family, { spouse: 100, ascendant: 50, child1: 50, child2: 100, child3plus: 200, maxDependents: 4 });
  assert.equal(cb.extra.health, 200);
  assert.equal(cb.verified, true);
  assert.equal(cb.note, undefined, '확인된 값이면 "확인하지 못했다" 안내를 지운다');
  assert.equal(cb.basis.url, 'https://cutis.cbe.go.kr/x');
  assert.equal(cb.year, 2026);

  // 계산도 DB 값으로 — 충북 12년 근속은 국가 기준(120점)이 아니라 10점/년 × 12 = 120점, 기본 1,000
  const calc = W.calcWelfare(
    { office: '충북', serviceYears: 12, spouse: true, dependents: 0, children: 1, hireMonth: null, fixedTerm: false },
    merged,
  );
  assert.equal(calc.base, 1000);
  assert.equal(calc.seniority, 120);
  assert.equal(calc.family, 100 + 50, '배우자 100 + 첫째 50');

  // 교육청 하나만 덮었으니 나머지는 기본값 그대로
  assert.deepEqual(merged.find((o) => o.code === '인천'), W.WELFARE_OFFICES.find((o) => o.code === '인천'));

  // 일부 칸만 온 payload — 온 칸만 덮고 나머지는 기본값
  const partial = W.applyOfficeRules(
    W.WELFARE_OFFICES,
    [{ code: '인천', payload: { base: 900 } }],
  ).find((o) => o.code === '인천');
  assert.equal(partial.base, 900);
  assert.deepEqual(partial.family, W.NATIONAL_RULE.family, '안 온 칸은 기본값');
  assert.equal(partial.verified, false, 'verified 를 주지 않으면 확인값이 아니다');

  // 범위 밖·형식 오류는 버린다
  const broken = W.applyOfficeRules(W.WELFARE_OFFICES, [
    {
      code: '부산',
      payload: { base: 'abc', seniority: { perYearAfter: 0, max: 999999 }, family: { spouse: 99999, ascendant: -1 }, extra: { health: 'x' } },
    },
  ]).find((o) => o.code === '부산');
  assert.equal(broken.base, W.NATIONAL_RULE.base, '숫자가 아니면 기본값');
  assert.deepEqual(broken.seniority, W.NATIONAL_RULE.seniority, 'perYearAfter 0 은 규칙이 아니다');
  assert.deepEqual(broken.family, W.NATIONAL_RULE.family, '범위 밖 가족 점수는 버린다');
  assert.equal(broken.extra.health, undefined);

  // jsonb 의 문자열 키({"1": 100})와 목록 밖 코드
  const lowCareer = W.applyOfficeRules(W.WELFARE_OFFICES, [
    { code: '대구', payload: { base: 800, extra: { lowCareer: { 1: 300, 2: '200', 9: 1 } } } },
    { code: '없는지역', payload: { base: 1234 } },
  ]);
  const daegu = lowCareer.find((o) => o.code === '대구');
  assert.deepEqual(daegu.extra.lowCareer, { 1: 300, 2: 200 });
  assert.equal(lowCareer.length, 17, '모르는 코드는 조용히 무시');

  // payload 가 없거나 객체가 아니면 기본값 그대로
  assert.deepEqual(W.applyOfficeRules(W.WELFARE_OFFICES, [{ code: '서울', payload: null }]), W.WELFARE_OFFICES);
}



// ── 2026-12-11: 청구 마감이 지난 날짜인지 — 계산기 "(이미 지난 날짜)" 안내 ─────
{
  // 서울 자율항목 청구 마감 2026. 12. 2. — 12월 11일에 열면 이미 지난 날짜다
  assert.deepEqual(W.claimDeadlineState('2026. 12. 2.', '2026-12-11'), { date: '2026-12-02', past: true });
  assert.deepEqual(W.claimDeadlineState('2026. 12. 2.', '2026-12-02'), { date: '2026-12-02', past: false }, '마감 당일은 아직 지나지 않았다');
  assert.deepEqual(W.claimDeadlineState('2026. 12. 15.', '2026-12-11'), { date: '2026-12-15', past: false }, '경기 12.15 는 아직');
  assert.deepEqual(W.claimDeadlineState('2026년 12월 2일', '2026-12-11').date, '2026-12-02');
  assert.deepEqual(W.claimDeadlineState('연말까지', '2026-12-11'), { date: null, past: false }, '날짜를 못 읽으면 판단하지 않는다');
  assert.deepEqual(W.claimDeadlineState(undefined, '2026-12-11'), { date: null, past: false });
  // 서울·경기 기본값이 실제로 그 날짜를 들고 있다 (지침 원문 확인값)
  assert.equal(W.officeRule('서울').claimDeadline, '2026. 12. 2.');
  assert.equal(W.officeRule('경기').claimDeadline, '2026. 12. 15.');
}

console.log('calc-welfare: ok');
