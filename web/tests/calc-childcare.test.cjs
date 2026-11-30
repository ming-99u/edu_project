// lib/calc-childcare.ts — 육아시간 계산 (node tests/calc-childcare.test.cjs)
//
// 지키려는 것
//  1) 「지방공무원 복무규정」 제7조의7⑧ — 36개월 범위 · 1일 최대 2시간(4시간 이하 근무일은 1시간)
//  2) 대상(만 8세 이하 또는 초2 이하)을 넘긴 자녀는 0시간이 아니라 "대상 아님"
//  3) 날짜가 없거나 미래면 계산하지 않는다(null)
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib/calc-childcare.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText;
const m = { exports: {} };
new Function('exports', 'require', 'module', code)(m.exports, require, m);
const C = m.exports;

const TODAY = '2026-11-30';

// ── 36개월 상한과 기본 시간 ─────────────────────────────────
const r = C.calcChildcare({ birthDate: '2023-05-01', usedMonths: 12, today: TODAY });
assert.equal(r.status, 'ok');
assert.equal(r.age, 3);
assert.equal(r.remainingMonths, 24);
assert.equal(r.workDaysPerMonth, 22);
assert.equal(r.hoursPerDay, 2);
assert.equal(r.hoursPerMonth, 44);
assert.equal(r.totalHours, 24 * 22 * 2, '남은 개월 × 월 근무일 × 2시간');
assert.equal(r.endsAt, '2028-11');
console.log('36 month cap passed');

// 사용한 개월이 36을 넘어도 36으로 본다
const allUsed = C.calcChildcare({ birthDate: '2023-05-01', usedMonths: 40, today: TODAY });
assert.equal(allUsed.status, 'used-up');
assert.equal(allUsed.remainingMonths, 0);
assert.equal(allUsed.totalHours, 0);
console.log('used up passed');

// ── 4시간 이하 근무일은 1시간 ───────────────────────────────
const partTime = C.calcChildcare({ birthDate: '2023-05-01', usedMonths: 0, weeklyHours: 20, today: TODAY });
assert.equal(partTime.hoursPerDay, 1, '주 20시간(하루 4시간) → 1일 1시간');
assert.equal(partTime.hoursPerMonth, 22);
const nearFull = C.calcChildcare({ birthDate: '2023-05-01', usedMonths: 0, weeklyHours: 25, today: TODAY });
assert.equal(nearFull.hoursPerDay, 2, '하루 5시간이면 2시간');
console.log('short workday passed');

// ── 대상 나이 (만 8세 이하) ────────────────────────────────
const tooOld = C.calcChildcare({ birthDate: '2017-01-01', usedMonths: 0, today: TODAY });
assert.equal(tooOld.status, 'not-eligible-age', '만 9세가 된 자녀는 대상이 아니다');
assert.equal(tooOld.totalHours, 0);
const stillYoung = C.calcChildcare({ birthDate: '2018-06-01', usedMonths: 0, today: TODAY });
assert.equal(stillYoung.status, 'ok', '만 8세는 대상');
assert.ok(stillYoung.monthsUntilAgeLimit > 0);
// 대상 나이까지 남은 개월이 36개월보다 짧으면 그쪽이 상한
const nearLimit = C.calcChildcare({ birthDate: '2018-06-01', usedMonths: 0, today: TODAY });
assert.equal(nearLimit.usableMonths, Math.min(36, nearLimit.monthsUntilAgeLimit));
assert.ok(nearLimit.usableMonths < 36, '곧 대상에서 벗어나는 자녀는 남은 개월로 제한된다');
console.log('age limit passed');

// ── 입력 없음·이상값 ────────────────────────────────────────
assert.equal(C.calcChildcare({ birthDate: '', usedMonths: 0, today: TODAY }), null);
assert.equal(C.calcChildcare({ birthDate: '2026/05/01', usedMonths: 0, today: TODAY }), null);
assert.equal(C.calcChildcare({ birthDate: '2027-05-01', usedMonths: 0, today: TODAY }), null, '미래 생년월일은 계산하지 않는다');
const weirdDays = C.calcChildcare({ birthDate: '2023-05-01', usedMonths: 0, workDaysPerMonth: 99, today: TODAY });
assert.equal(weirdDays.workDaysPerMonth, 22, '이상한 근무일 수는 기본값으로');
console.log('invalid input passed');

// ── 근거·가정 ───────────────────────────────────────────────
assert.ok(C.CHILDCARE_BASIS.label.includes('제7조의7'));
assert.ok(C.CHILDCARE_ASSUMPTIONS.some((s) => s.includes('36개월')));
assert.ok(C.CHILDCARE_ASSUMPTIONS.some((s) => s.includes('초등학교 2학년')));
console.log('basis passed');
