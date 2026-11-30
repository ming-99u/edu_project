// lib/calc-leave.ts — 교직원 연가 일수 계산 (node tests/calc-leave.test.cjs)
//
// 지키려는 것
//  1) 「지방공무원 복무규정」 제7조(2024-07-02 개정) 표와 한 칸도 어긋나지 않는다
//  2) 연가보상비 20일 상한 · 다음 해 +1일 조건 · 유사경력 3일(5년 미만) · 시간선택제 비례
//  3) 교원은 참고값(referenceOnly) — 「교원휴가에 관한 예규」 확인 전이므로 단정하지 않는다
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib/calc-leave.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText;
const m = { exports: {} };
new Function('exports', 'require', 'module', code)(m.exports, require, m);
const L = m.exports;

// ── 표 (2024-07-02 개정) ─────────────────────────────────────
const table = [
  [0, null], [1, 11], [11, 11],
  [12, 15], [35, 15],
  [36, 16], [47, 16],
  [48, 17], [59, 17],
  [60, 20], [71, 20],
  [72, 21], [240, 21],
];
for (const [months, days] of table) {
  assert.equal(L.leaveDaysForMonths(months), days, `재직 ${months}개월 → ${days}일`);
}
assert.equal(L.leaveDaysForMonths(-1), null, '음수 재직기간은 계산하지 않는다');
assert.equal(L.leaveDaysForMonths(NaN), null);
console.log('leave table passed');

// ── 기본 계산 ────────────────────────────────────────────────
const oneYear = L.calcLeave({ months: 12, kind: 'official' });
assert.equal(oneYear.entitlement, 15);
assert.equal(oneYear.used, 0);
assert.equal(oneYear.remaining, 15);
assert.equal(oneYear.compensable, 15);
assert.equal(oneYear.referenceOnly, false);
assert.equal(oneYear.nextYearBonus, 0);

const used = L.calcLeave({ months: 12, kind: 'official', used: 6 });
assert.equal(used.remaining, 9);
assert.equal(used.compensable, 9, '남은 9일은 모두 보상 가능');

const over20 = L.calcLeave({ months: 120, kind: 'official', used: 0 });
assert.equal(over20.entitlement, 21);
assert.equal(over20.remaining, 21);
assert.equal(over20.compensable, 20, '연가보상비는 20일을 넘을 수 없다');

const overUsed = L.calcLeave({ months: 12, kind: 'official', used: 99 });
assert.equal(overUsed.used, 15, '사용일수는 연가일수를 넘지 않는다');
assert.equal(overUsed.remaining, 0);
console.log('basic calculation passed');

// ── 유사경력 3일 — 5년 미만일 때만 ──────────────────────────
const similar = L.calcLeave({ months: 24, kind: 'official', similarCareer: true });
assert.equal(similar.table, 15);
assert.equal(similar.similarBonus, 3);
assert.equal(similar.entitlement, 18);
const similarOver5 = L.calcLeave({ months: 60, kind: 'official', similarCareer: true });
assert.equal(similarOver5.similarBonus, 0, '5년 이상은 유사경력 가산을 붙이지 않는다');
assert.equal(similarOver5.entitlement, 20);
console.log('similar career passed');

// ── 시간선택제 — 주당 근무시간 비례 ────────────────────────
const partTime = L.calcLeave({ months: 12, kind: 'official', weeklyHours: 20 });
assert.equal(partTime.ratio, 0.5);
assert.equal(partTime.entitlement, 7.5);
const fullTime = L.calcLeave({ months: 12, kind: 'official', weeklyHours: 40 });
assert.equal(fullTime.ratio, 1);
assert.equal(fullTime.entitlement, 15);
const weirdHours = L.calcLeave({ months: 12, kind: 'official', weeklyHours: 60 });
assert.equal(weirdHours.ratio, 1, '40시간을 넘는 값은 전일제로 본다');
console.log('part time passed');

// ── 다음 해 +1일 (조 ③) ─────────────────────────────────────
assert.equal(L.calcLeave({ months: 12, kind: 'official', noAbsence: true }).nextYearBonus, 0, '한 조건만으로는 +1일 아님');
assert.equal(L.calcLeave({ months: 12, kind: 'official', noSickLeaveOrUnpaid: true }).nextYearBonus, 0);
assert.equal(
  L.calcLeave({ months: 12, kind: 'official', noAbsence: true, noSickLeaveOrUnpaid: true }).nextYearBonus,
  1,
);
console.log('next year bonus passed');

// ── 교원은 참고값 ────────────────────────────────────────────
const teacher = L.calcLeave({ months: 36, kind: 'teacher' });
assert.equal(teacher.entitlement, 16, '계산은 같은 표로 하되');
assert.equal(teacher.referenceOnly, true, '교원은 예규 확인 전 참고값으로 표시한다');
assert.ok(L.LEAVE_BASIS.teachers.label.includes('교원휴가에 관한 예규'));
console.log('teacher reference passed');

// ── 입력 없음·이상값 ────────────────────────────────────────
assert.equal(L.calcLeave({ months: 0, kind: 'official' }), null, '1개월 미만은 결과 카드를 그리지 않는다');
assert.equal(L.calcLeave({ months: -5, kind: 'official' }), null);
console.log('invalid input passed');

// ── 재직기간 개월 수 ────────────────────────────────────────
assert.equal(L.monthsBetween('2025-03-01', '2026-11-30'), 20);
assert.equal(L.monthsBetween('2026-11-01', '2026-11-30'), 0, '같은 달은 0개월');
assert.equal(L.monthsBetween('2026-12-01', '2026-11-30'), null, '미래 임용일은 계산하지 않는다');
assert.equal(L.monthsBetween('2026/03/01', '2026-11-30'), null, '형식이 다르면 null');
assert.ok(L.LEAVE_ASSUMPTIONS.length >= 3, '가정 목록을 화면에 붙인다');
console.log('months between passed');
