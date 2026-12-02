// lib/calc-params.ts — 계산기 주소 파라미터 (node tests/calc-params.test.cjs)
//
// 지키려는 것
//  1) 링크로 넘긴 값이 계산기에 그대로 들어간다 (교육청·근속·자녀 수·임용일)
//  2) 이상한 값은 조용히 기본값 — 범위 밖 숫자·날짜 형식 오류가 계산을 망치지 않는다
//  3) 링크를 만들 때 기본값은 빼서 짧게 만든다
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib/calc-params.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText;
const m = { exports: {} };
new Function('exports', 'require', 'module', code)(m.exports, require, m);
const C = m.exports;

const OFFICES = ['서울', '경기', '인천'];

// ── 맞춤형복지 ─────────────────────────────────────────────
{
  const p = C.parseWelfareParams(
    new URLSearchParams('office=경기&years=12&spouse=1&dependents=1&children=2&hire=3&fixed=1&months=10&health=1&optout=72'),
    OFFICES,
  );
  assert.equal(p.office, '경기');
  assert.equal(p.years, 12);
  assert.equal(p.spouse, true);
  assert.equal(p.dependents, 1);
  assert.equal(p.children, 2);
  assert.equal(p.hireMonth, 3);
  assert.equal(p.fixedTerm, true);
  assert.equal(p.contractMonths, 10);
  assert.equal(p.healthCheckup, true);
  assert.equal(p.optOut, 72);
}
{
  // 모르는 교육청·범위 밖 숫자·이상한 날짜는 버린다
  const p = C.parseWelfareParams(new URLSearchParams('office=화성&years=99&children=-1&hire=13&months=99&optout=abc'), OFFICES);
  assert.equal(p.office, undefined);
  assert.equal(p.years, undefined);
  assert.equal(p.children, undefined);
  assert.equal(p.hireMonth, undefined);
  assert.equal(p.contractMonths, undefined);
  assert.equal(p.optOut, undefined);
}
{
  // 이전 발령은 hire=before
  const p = C.parseWelfareParams(new URLSearchParams('hire=before'), OFFICES);
  assert.equal(p.hireMonth, null);
}
{
  const query = C.buildWelfareQuery({
    office: '서울', years: 0, spouse: false, dependents: 0, children: 0, hireMonth: null,
    fixedTerm: false, contractMonths: 0, healthCheckup: false, optOut: 0,
  });
  assert.equal(query, '', '기본값만 있으면 주소를 더럽히지 않는다');
  const q2 = new URLSearchParams(
    C.buildWelfareQuery({
      office: '경기', years: 12, spouse: true, dependents: 0, children: 2, hireMonth: 3,
      fixedTerm: true, contractMonths: 10, healthCheckup: false, optOut: 0,
    }),
  );
  assert.equal(q2.get('office'), '경기');
  assert.equal(q2.get('years'), '12');
  assert.equal(q2.get('spouse'), '1');
  assert.equal(q2.get('children'), '2');
  assert.equal(q2.get('hire'), '3');
  assert.equal(q2.get('fixed'), '1');
  assert.equal(q2.get('months'), '10');
  assert.equal(q2.get('dependents'), null, '0 은 싣지 않는다');
}

// ── 연가 ────────────────────────────────────────────────────
{
  const p = C.parseLeaveParams(new URLSearchParams('kind=teacher&hired=2019-03-01&used=6&weekly=20&similar=1&noabsence=1&nosick=0'));
  assert.equal(p.kind, 'teacher');
  assert.equal(p.hiredAt, '2019-03-01');
  assert.equal(p.used, 6);
  assert.equal(p.weekly, 20);
  assert.equal(p.similar, true);
  assert.equal(p.noAbsence, true);
  assert.equal(p.noSick, false);
}
{
  const p = C.parseLeaveParams(new URLSearchParams('kind=원장&hired=2019-02-31&used=1.5&weekly=60'));
  assert.equal(p.kind, undefined);
  assert.equal(p.hiredAt, undefined, '없는 날짜(2월 31일)는 버린다');
  assert.equal(p.used, 1.5, '0.5일 단위 사용도 받는다');
  assert.equal(p.weekly, undefined);
}
{
  assert.equal(
    C.buildLeaveQuery({ kind: 'official', hiredAt: '2019-03-01', used: 6, weekly: 0, similar: false, noAbsence: false, noSick: false }),
    'hired=2019-03-01&used=6',
  );
}

// ── 육아시간 ───────────────────────────────────────────────
{
  const p = C.parseChildcareParams(new URLSearchParams('birth=2021-05-01&used=12&days=20&mode=part&weekly=20'));
  assert.equal(p.birthDate, '2021-05-01');
  assert.equal(p.usedMonths, 12);
  assert.equal(p.workDays, 20);
  assert.equal(p.mode, 'part');
  assert.equal(p.weekly, 20);
}
{
  const p = C.parseChildcareParams(new URLSearchParams('used=40&days=0&mode=half'));
  assert.equal(p.usedMonths, undefined, '36개월을 넘는 사용 개월은 버린다');
  assert.equal(p.workDays, undefined);
  assert.equal(p.mode, undefined);
}
{
  assert.equal(
    C.buildChildcareQuery({ birthDate: '2021-05-01', usedMonths: 0, workDays: 22, mode: 'full', weekly: 0 }),
    'birth=2021-05-01',
  );
}

console.log('calc-params: ok');
