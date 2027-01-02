// lib/practice.ts — 실무 체크포인트(guide.practice) 파싱 (node tests/practice.test.cjs)
//
// 지키려는 것
//  1) confidence none(스캔 PDF 등)이면 블록을 그리지 않는다 — 빈 카드가 "확인했는데 없다" 처럼 보이면 안 된다
//  2) 원문에 없는 것을 화면이 만들지 않는다 — 메뉴 경로가 없으면 시스템 이름만으로 경로를 지어내지 않는다
//  3) 길이·개수 상한을 넘긴 값은 잘라서라도 화면을 깨뜨리지 않는다
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib/practice.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText;
const m = { exports: {} };
new Function('exports', 'require', 'module', code)(m.exports, require, m);
const P = m.exports;

// ── 그릴 것이 없으면 null ────────────────────────────────────
assert.equal(P.parsePractice(null), null);
assert.equal(P.parsePractice(undefined), null);
assert.equal(P.parsePractice([]), null);
assert.equal(P.parsePractice('practice'), null);
assert.equal(P.parsePractice({ confidence: 'none', steps: [{ action: '신청' }] }), null, 'confidence none 은 숨긴다');
assert.equal(P.parsePractice({ confidence: 'high' }), null, '보여 줄 절차가 없으면 숨긴다');
assert.equal(P.parsePractice({ confidence: 'high', basis: [{ quote: '①②③' }] }), null, '근거만 있는 카드는 그리지 않는다');
assert.equal(P.parsePractice({ confidence: 'low', steps: [{ action: '  ' }] }), null, '빈 단계는 세지 않는다');
console.log('empty cases passed');

// ── 정상 문서 ────────────────────────────────────────────────
const full = P.parsePractice({
  version: 1,
  confidence: 'high',
  approvalPath: 'mixed',
  approvalNote: '기관 내부결재 → 시스템 점수 배정 → 복지점수 청구',
  steps: [
    { n: 1, actor: '신청자', action: '건강검진 완료', system: '', note: '' },
    { n: 2, actor: '행정실', action: '신청서 접수', system: 'K-에듀파인' },
    '③ 증빙자료 확인',
  ],
  docs: [{ name: '신청서', form: '붙임3', when: '항상' }, '재직증명서'],
  season: { vacation: '가능', note: '지급은 학기 중 처리' },
  neis: [{ system: 'NEIS', path: '복무 > 휴가신청' }],
  basis: [{ quote: '① 재직기간 중 건강검진 완료 ② (붙임3) 내 [서식2] 신청서 및 ⇨ ③ 증빙자료 확인', from: '2026학년도 운영계획.hwpx' }],
});
assert.equal(full.confidence, 'high');
assert.equal(full.approvalPath, 'mixed');
assert.equal(full.approvalNote, '기관 내부결재 → 시스템 점수 배정 → 복지점수 청구');
assert.equal(full.steps.length, 3);
assert.equal(full.steps[2].n, 3, '문자열 단계는 순번을 붙인다');
assert.equal(full.steps[2].action, '③ 증빙자료 확인');
assert.equal(full.steps[1].system, 'K-에듀파인');
assert.equal(full.docs.length, 2);
assert.equal(full.docs[0].form, '붙임3');
assert.equal(full.docs[1].form, '');
assert.equal(full.season.vacation, '가능');
assert.equal(full.systems.length, 1);
assert.equal(full.systems[0].path, '복무 > 휴가신청');
assert.equal(full.basis[0].from, '2026학년도 운영계획.hwpx');
assert.equal(P.APPROVAL_LABEL.mixed, '학교 결재 + 교육청 제출');
console.log('full document passed');

// ── 원문에 없는 경로를 지어내지 않는다 ───────────────────────
const noPath = P.parsePractice({ confidence: 'low', neis: [{ system: 'NEIS' }, { system: '복지포털', note: '본인 직접 신청' }] });
assert.equal(noPath.systems.length, 1, '경로도 메모도 없으면 버린다');
assert.equal(noPath.systems[0].system, '복지포털');
assert.equal(noPath.systems[0].path, '');
console.log('no invented path passed');

// ── 알 수 없는 값은 안전한 쪽으로 ────────────────────────────
const weird = P.parsePractice({
  confidence: 'HIGH!',
  approvalPath: 'school-ish',
  steps: [{ n: -3, action: 'x' }, { n: 'two', action: '접수' }],
});
assert.equal(weird.confidence, 'low', "confidence 는 high/low 만 — 모르는 값은 low(주의 안내를 단다)");
assert.equal(weird.approvalPath, 'unknown', '모르는 결재선 값은 unknown');
assert.equal(weird.steps[0].n, 1, '이상한 순번은 자리 순서로');
assert.equal(P.APPROVAL_LABEL[weird.approvalPath], '절차 확인 필요');

// 상한 — 단계 8 · 서류 16 · 시스템 3 · 근거 3, 문장 길이도 자른다 (2027-01-02 서류 8 → 16)
const many = P.parsePractice({
  confidence: 'high',
  steps: Array.from({ length: 12 }, (_, i) => ({ action: `단계 ${i}` })),
  docs: Array.from({ length: 20 }, (_, i) => `서류 ${i}`),
  neis: Array.from({ length: 6 }, (_, i) => ({ system: `S${i}`, path: `메뉴 ${i}` })),
  basis: Array.from({ length: 6 }, (_, i) => ({ quote: `근거 ${i}` })),
  approvalNote: '가'.repeat(400),
});
assert.equal(many.steps.length, 8);
assert.equal(many.docs.length, 16, '최종합격자 제출서류까지 16개를 보여 준다');
assert.equal(many.systems.length, 3);
assert.equal(many.basis.length, 3);
assert.ok(many.approvalNote.length <= 200);
assert.ok(many.approvalNote.endsWith('…'));

// 태그·줄바꿈은 한 줄로 정리한다
const messy = P.parsePractice({ confidence: 'high', approvalNote: '<b>학교장</b>\n 결재   후\n교육지원청 제출' });
assert.equal(messy.approvalNote, '학교장 결재 후 교육지원청 제출');
console.log('bounds and cleanup passed');

// ── 빈약한 블록은 그리지 않는다 (2026-12-04) ─────────────────
// 「NEIS > 기본」 한 줄만 남으면 제목·경고문만 있는 빈 카드가 되어 "덜 만든 기능"처럼 보였다.
const thinOnlyMenu = P.parsePractice({ confidence: 'low', neis: [{ system: 'NEIS', path: '기본' }] });
assert.equal(P.isThinPractice(thinOnlyMenu), true, '「NEIS > 기본」 한 줄은 얇다');
assert.equal(P.isThinPractice(P.parsePractice({ confidence: 'high', neis: [{ system: 'NEIS', path: '복무 > 휴가신청' }] })), false, '두 단계 메뉴 경로는 내용');
assert.equal(P.isThinPractice(P.parsePractice({ confidence: 'low', neis: [{ system: '복지포털', note: '본인 직접 신청' }] })), false, '설명이 있으면 내용');
assert.equal(P.isThinPractice(P.parsePractice({ confidence: 'low', steps: [{ action: '신청서 제출' }] })), false, '단계가 있으면 내용');
assert.equal(P.parsePractice({ confidence: 'high', approvalPath: 'school' }), null, '결재선 배지만 있고 절차가 없으면 블록 자체를 그리지 않는다');
console.log('thin practice passed');

// ── 서류 이름·서식 번호 분리 (2026-12-14) ─────────────────────
// 원문 표에서 이름과 붙임 번호가 붙어 나와도 화면에서는 "이름 + 배지"로 갈라 보이게 한다.
const glued = P.parsePractice({
  confidence: 'high',
  steps: [{ action: '신청서를 제출한다' }],
  docs: [
    { name: '채용서류 반환청구서붙임 1-4', form: '', when: '항상' },
    { name: '1.응시원서', form: '', when: '항상' },
    { name: '[붙임2]자기소개서', form: '', when: '항상' },
    { name: '재직증명서', form: '[붙임 3]', when: '항상' },
  ],
});
const docs = glued.docs;
assert.equal(docs[0].name, '채용서류 반환청구서', '이름에 붙은 붙임 번호는 떼어 낸다');
assert.equal(docs[0].form, '붙임 1-4', '떼어 낸 번호는 서식 배지로 옮긴다');
assert.equal(docs[1].name, '응시원서', '앞의 줄번호는 지운다');
assert.equal(docs[2].name, '자기소개서', '대괄호로 감싼 붙임 번호도 떼어 낸다');
assert.equal(docs[2].form, '붙임2');
assert.equal(docs[3].name, '재직증명서', '번호가 없으면 이름은 그대로');
assert.equal(docs[3].form, '붙임 3', '서식 배지의 대괄호는 벗긴다');
assert.equal(P.tidyDocName('1. 서식', '').name, '서식');
assert.equal(P.tidyDocName('', '배지만').name, '');
console.log('doc form number passed');
