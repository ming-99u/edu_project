// lib/program-guide.ts — 해설(guide) 파싱: 체크리스트 관계 · 실무 체크포인트 · 옛 후기 칸 제거 (node tests/content-helpers.test.cjs)
//
// 지키려는 것
//  1) 웹 후기(reviews)·신청 팁(tips)·회원 후기 요약(site_tips)은 2026-11-30 에 걷었다 — DB 값이 남아 있어도 화면 필드가 되살아나지 않는다
//  2) 실무 체크포인트(practice)는 lib/practice.ts 가 거른 것만 화면에 쓴다
//  3) 체크리스트 관계(any/all)는 그대로
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');
function load(file) {
  const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib', file), 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
  const m = { exports: {} };
  new Function('exports', 'require', 'module', code)(m.exports, (id) => (id.startsWith('./') ? load(id.slice(2) + '.ts') : require(id)), m);
  return m.exports;
}
const pg = load('program-guide.ts');

// ── 옛 후기 칸은 화면 필드로 돌아오지 않는다 ───────────────────
const legacy = pg.parseGuide({
  reviews: [{ summary: '주민센터 방문 신청 후 약 2주 만에 첫 지급을 받았다는 후기예요.', site: '네이버 블로그', url: 'https://blog.naver.com/a/1', date: '2026-09' }],
  tips: [{ text: '등본은 미리 떼어 두세요', url: 'https://blog.naver.com/a/1' }],
  site_tips: ['신청부터 입금까지 3주 걸렸어요'],
  documents: ['신청서'],
});
assert.equal(legacy.reviews, undefined, '웹 후기(reviews)는 파싱하지 않는다');
assert.equal(legacy.tips, undefined, '신청 팁(tips)은 파싱하지 않는다');
assert.equal(legacy.siteTips, undefined, '회원 후기 요약(site_tips)은 파싱하지 않는다');
assert.deepEqual(legacy.documents, ['신청서'], '나머지 칸은 그대로');
assert.equal(pg.parseGuide({ reviews: [{ summary: 'x', site: 'y', url: 'https://a.b/c', date: '2026-01' }] }), null, '후기만 있으면 해설 카드도 없다');
console.log('legacy review fields removed');

// ── 체크리스트 관계 — any 는 "이 중 하나", 모르면 all. 항목 없으면 mode 도 없다 ──
assert.equal(pg.parseGuide({ checklist: ['외국인등록증이 있나요?', '귀화했나요?'], checklist_mode: 'any' }).checklistMode, 'any');
assert.equal(pg.parseGuide({ checklist: ['만 19~34세인가요?'] }).checklistMode, 'all');
assert.equal(pg.parseGuide({ checklist: ['a'], checklist_mode: 'weird' }).checklistMode, 'all');
assert.equal(pg.parseGuide({ faq: [{ q: 'q', a: 'a' }] }).checklistMode, undefined);
console.log('checklist checks passed');

// ── 실무 체크포인트는 parseGuide 의 practice 로만 들어간다 ─────
const withPractice = pg.parseGuide({
  practice: {
    version: 1,
    confidence: 'high',
    approvalPath: 'mixed',
    approvalNote: '기관 내부결재 → 시스템 점수 배정 → 복지점수 청구',
    steps: [
      { n: 1, actor: '신청자', action: '건강검진 완료' },
      { n: 2, actor: '행정실', action: '신청서 접수' },
    ],
    docs: [{ name: '신청서', form: '붙임3' }],
    basis: [{ quote: '① 재직기간 중 건강검진 완료', from: '운영계획.hwpx' }],
  },
});
assert.ok(withPractice.practice, 'practice 가 실린다');
assert.equal(withPractice.practice.steps.length, 2);
assert.equal(withPractice.practice.approvalPath, 'mixed');
assert.equal(pg.parseGuide({ practice: { confidence: 'none' } }), null, 'confidence none 이면 카드 자체가 없다');
assert.equal(pg.parseGuide({ practice: { confidence: 'high' } }), null, '보여 줄 절차가 없으면 카드도 없다');
console.log('practice wiring checks passed');
