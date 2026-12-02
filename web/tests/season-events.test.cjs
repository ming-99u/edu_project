// data/season-events.ts · lib/season.ts — 시즌 타임라인 (node tests/season-events.test.cjs)
//
// 지키려는 것
//  1) 근거(basis.url) 없는 일정은 데이터에 들어오지 않는다 — 날짜를 추정해 넣으면 그 날짜를 믿고 움직인다
//  2) 날짜가 원문에 없는 일정(보수 지급일 등)은 "1월 중" — 화면이 20일 같은 날짜를 지어내지 않는다
//  3) 음력(설날·추석)은 양력 날짜로 바꾸지 않는다
//  4) 1차 시드는 검토서에서 근거가 확인된 10건
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

function loadFile(full) {
  const code = ts.transpileModule(fs.readFileSync(full, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;
  const m = { exports: {} };
  const localRequire = (id) => {
    if (id.startsWith('../') || id.startsWith('./')) {
      const target = path.resolve(path.dirname(full), id);
      return loadFile(target.endsWith('.ts') ? target : `${target}.ts`);
    }
    return require(id);
  };
  new Function('exports', 'require', 'module', code)(m.exports, localRequire, m);
  return m.exports;
}

const EVENTS = loadFile(path.join(__dirname, '../data/season-events.ts'));
const S = loadFile(path.join(__dirname, '../lib/season.ts'));
const list = EVENTS.SEASON_EVENTS;

// ── 근거 없는 일정은 없다 ────────────────────────────────────
assert.equal(list.length, 10, '1차 시드는 근거가 확인된 10건');
for (const event of list) {
  assert.ok(event.basis && event.basis.url.startsWith('https://'), `${event.id}: 근거 링크 필수`);
  assert.ok(event.basis.label.length > 4, `${event.id}: 근거 이름`);
  assert.equal(event.verifiedAt, '2026-11-30', `${event.id}: 확인일`);
  assert.ok(EVENTS.SEASON_CATEGORIES.includes(event.category), `${event.id}: 분야는 6종 중 하나`);
}
const ids = new Set(list.map((e) => e.id));
assert.equal(ids.size, list.length, 'id 는 중복되지 않는다');
console.log('basis required passed');

// ── 보수 지급일에는 날짜를 지어내지 않는다 ──────────────────
const addon = list.find((e) => e.id === 'regular-allowance-addon');
assert.equal(addon.timing.kind, 'monthly');
assert.equal(addon.timing.day, undefined, '보수 지급일(20일 등)을 추측해 넣지 않는다');
const addonEntry = S.eventsInMonth(list, 3).find((e) => e.event.id === 'regular-allowance-addon');
assert.equal(addonEntry.day, null);
assert.equal(S.whenLabel(addonEntry), '3월 중');
console.log('no invented payday passed');

// ── 음력은 양력으로 바꾸지 않는다 ───────────────────────────
const seollal = S.floatingEvents(list).find((e) => e.event.id === 'holiday-pay-seollal');
assert.equal(seollal.lunar, true);
assert.equal(seollal.month, null);
assert.equal(S.whenLabel(seollal), '음력 설날');
assert.equal(S.eventsInMonth(list, 2).some((e) => e.event.id === 'holiday-pay-seollal'), false, '2월에 끼워 넣지 않는다');
console.log('lunar passed');

// ── 달력 펼치기 ─────────────────────────────────────────────
const jan = S.eventsInMonth(list, 1);
assert.ok(jan.some((e) => e.event.id === 'pay-step'), '호봉 승급은 매월 1일');
assert.ok(jan.some((e) => e.event.id === 'regular-allowance-jan'), '1월 정근수당');
const janPayStep = jan.find((e) => e.event.id === 'pay-step');
assert.equal(janPayStep.day, 1);
assert.equal(S.whenLabel(janPayStep), '1월 1일');
const dec = S.eventsInMonth(list, 12);
assert.ok(dec.some((e) => e.event.id === 'leave-compensation-limit'), '12월 연가 보상 확인');
const gyeonggi = S.floatingEvents(list).find((e) => e.event.id === 'gyeonggi-welfare-claim');
assert.equal(gyeonggi.event.office, '경기');
assert.equal(S.whenLabel(gyeonggi), '교육청 안내 확인');
console.log('expand passed');

// ── 홈 위젯: 오늘 이후 가까운 일정 ─────────────────────────
const upcoming = S.upcoming(list, '2026-12-01', 3);
assert.ok(upcoming.length >= 1 && upcoming.length <= 3);
assert.equal(new Set(upcoming.map((u) => u.entry.event.title)).size, upcoming.length, '같은 일정(호봉 승급 매월 1일)은 한 번만');
assert.ok(upcoming[0].days <= 40, '가장 가까운 일정이 먼저');
assert.ok(upcoming[0].days >= 0);
assert.ok(upcoming[0].date >= '2026-12-01');
assert.deepEqual(
  upcoming.map((u) => u.days),
  [...upcoming.map((u) => u.days)].sort((a, b) => a - b),
  '가까운 순서',
);
const endOfYear = S.upcoming(list, '2026-12-31', 3);
assert.ok(endOfYear[0].date.startsWith('2027-'), '연말에는 다음 해 일정이 이어진다');
assert.deepEqual(S.upcoming(list, 'not-a-date', 3), [], '날짜가 이상하면 빈 목록(화면이 깨지지 않게)');
console.log('upcoming passed');

// ── 날짜 범위 일정 ──────────────────────────────────────────
const range = S.expand({ ...list[0], timing: { kind: 'month-range', from: 3, to: 4 } });
assert.deepEqual(range.map((r) => r.month), [3, 4]);
console.log('range passed');
