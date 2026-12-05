// lib/doc-type.ts — 글 유형(공고형·자료형·서식형)·기간 칸·지침 마감일 (node tests/doc-type.test.cjs)
//
// 2026-12-05: 지침·자료형 글의 상세가 "적용 기간: 상시 신청 가능" 으로 나오고, 지침 본문에
// "청구 마감: 2026. 12. 15." 이 적혀 있어도 화면에 드러나지 않던 문제를 고친 규칙을 확인한다.
const assert = require('node:assert/strict');
const { lib } = require('./_load-ts.cjs');

const doc = lib('doc-type');

// ── 유형 판정 ───────────────────────────────────────────────
assert.equal(doc.docKind('2026년 단체협약 해설 및 이행계획'), 'material');
assert.equal(doc.docKind('부산광역시교육감 소속 지방공무원 유연근무제 운영지침(2025 개정)'), 'material');
assert.equal(doc.docKind('2026년 교육공무직원 맞춤형복지제도 운영계획'), 'material');
assert.equal(doc.docKind('2026년 맞춤형복지 신청서 서식'), 'form');
assert.equal(doc.docKind('2026년 교육공무직원 채용 공고'), 'notice');
assert.equal(doc.docKind('2026년도 공무원 주택임차비 지원 계획'), 'notice');
assert.equal(doc.docKind(''), 'notice');
assert.equal(doc.docKind(null), 'notice');

// 가공 결과(guide.doc_type)가 있으면 제목보다 그것을 먼저 믿는다
assert.equal(doc.docKind('2026년 안내', 'material'), 'material');
assert.equal(doc.docKind('2026년 운영지침', 'notice'), 'notice', '제목에 지침이 있어도 가공 판정이 공고면 공고');
assert.equal(doc.docKind('2026년 안내', '이상한 값'), 'notice');

assert.equal(doc.isGuideDoc('2026년 단체협약 해설 및 이행계획'), true);
assert.equal(doc.isGuideDoc('2026년 채용 공고'), false);

// ── 카드 마감 문구·기간 칸 이름 ──────────────────────────────
assert.equal(doc.deadlineNote('2026년 유연근무제 운영지침'), '2026년 기준');
assert.equal(doc.deadlineNote('유연근무제 운영지침'), doc.NO_PERIOD_TEXT, '카드와 상세가 같은 기간 문구를 쓴다');
assert.equal(
  doc.periodValue('유연근무제 운영지침', '상시 신청 가능', { kind: 'material' }),
  doc.NO_PERIOD_TEXT,
  '상세 적용 기간도 카드와 같은 말',
);
assert.equal(doc.deadlineNote('2026년 채용 공고'), '일정 확인 필요');

assert.equal(doc.periodLabel('2026년 유연근무제 운영지침'), '적용 기간');
assert.equal(doc.periodLabel('2026년 채용 공고'), '신청 기간');
assert.equal(doc.periodLabel('2026년 안내', 'material'), '적용 기간');

// ── 지침에 적힌 명시적 마감일 ────────────────────────────────
assert.equal(doc.guideDeadlineLabel({ date: '2026-12-15', label: '청구 마감' }), '2026년 12월 15일 청구 마감');
assert.equal(doc.guideDeadlineLabel({ date: '2026-12-15' }), '2026년 12월 15일 마감');
assert.equal(doc.guideDeadlineLabel({ date: '2026-12' }), '', '날짜 모양이 아니면 쓰지 않는다');
assert.equal(doc.guideDeadlineLabel(null), '');

// "상시 신청 가능" 으로 뭉개지 않는다 — 지침에 적힌 청구 마감일을 쓴다
assert.equal(
  doc.periodValue('2026년 공무원 맞춤형복지제도 운영계획', '상시 신청 가능', {
    deadline: { date: '2026-12-15', label: '청구 마감' },
  }),
  '2026년 12월 15일 청구 마감',
);
// 마감일이 없으면 자료형은 "2026년 기준" — 지침은 상시 신청하는 글이 아니다
assert.equal(doc.periodValue('2026년 단체협약 해설 및 이행계획', '상시 신청 가능'), '2026년 기준');
assert.equal(doc.periodValue('단체협약 해설', '상시 신청 가능'), '원문에 적힌 적용 기간 확인');
// 공고형은 그대로
assert.equal(doc.periodValue('2026년 채용 공고', '상시 신청 가능'), '상시 신청 가능');
// 실제 날짜가 있으면 그 값이 먼저다 (지침 마감일이 있어도 기간 표시를 덮지 않는다)
assert.equal(
  doc.periodValue('2026년 유연근무제 운영지침', '1월 1일 ~ 12월 31일', {
    deadline: { date: '2026-12-15', label: '청구 마감' },
  }),
  '1월 1일 ~ 12월 31일',
);
assert.equal(doc.periodValue('2026년 채용 공고', '3월 2일 ~ 3월 20일'), '3월 2일 ~ 3월 20일');

console.log('doc-type checks passed');
