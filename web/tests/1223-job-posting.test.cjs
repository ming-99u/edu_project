// 2026-12-23 점검 — JobPosting 고용주·고용형태·급여 (pen_job:1187158 · 1187165 · 1187166 · 1187173)
//   node tests/1223-job-posting.test.cjs
const assert = require('node:assert/strict');
const { lib } = require('./_load-ts.cjs');

const J = lib('job-posting');
const TODAY = '2026-12-23';

const base = {
  region: '부산',
  organization: '부산광역시교육청',
  datePosted: '2026-12-22',
  url: 'https://edu.mmooaa.com/post/pen-job-test',
  sourceCode: 'pen_job',
};

// ── 1187158: 고용주가 부서명 "교무센터"로 나갔다 → 장산중학교 ──────────────────
const BODY_158 =
  '<p>1) 방문 접수 : 2층 교무센터1, 교육과정부</p><p>기타 자세한 사항은 장산중학교 교육과정부로 문의 바람.</p>';
assert.equal(J.hiringOrgName('2027학년도 자유학기제 활동 프로그램 개인위탁 운영자 모집(장산중)', BODY_158, '부산광역시교육청'), '장산중학교');
assert.equal(
  J.hiringOrgName('2027학년도 자유학기제 활동 프로그램 개인위탁 운영자 모집', '<p>1) 방문 접수 : 2층 교무센터1, 교육과정부</p>', '부산광역시교육청', '부산 장산중학교가 활동 프로그램을 맡을 개인위탁 운영자 4명을 모집합니다.'),
  '장산중학교',
  '본문에 부서명만 있어도 요약문의 학교명을 쓴다',
);
const ld158 = J.jobPostingJsonLd(
  {
    ...base,
    title: '2027학년도 자유학기제 활동 프로그램 개인위탁 운영자 모집(장산중)',
    sourceId: 'pen-job-1187158',
    body: BODY_158,
    description: '부산 장산중학교가 2027학년도 자유학기제 활동 프로그램을 맡을 개인위탁 운영자 4명을 모집합니다.',
    validThrough: '2026-12-29',
    amount: '강사료 시간당 30,000원',
    target: '해당 분야 전문 능력 또는 자격증 소지자',
  },
  TODAY,
);
assert.equal(ld158.hiringOrganization.name, '장산중학교');
assert.equal(ld158.identifier.name, '장산중학교');
assert.equal(ld158.identifier.value, 'pen-job-1187158');

// ── 1187165: 동성초(사립) 조리실무사 — 무기계약(정년퇴직일까지) → FULL_TIME ──────
const title165 = '동성초(사립) 조리실무사 1명 — 월 2,144,500원, 2027.1.6. 11:00 마감';
const body165 =
  '<p>가. 계약기간: 채용일로부터 ~ 정년퇴직일까지</p><p>3개월 수습 후 무기계약 확정 또는 근로계약 해지</p><p>근무 형태 : 주40시간, 1일 8시간</p>';
assert.equal(J.employmentTypeOf(title165, '지방공무원법 결격사유 없는 자', '급식비 160,000원 + 위험수당 70,000원'), null, '화면 칸에는 단서가 없다');
assert.equal(J.employmentTypeOf(body165), 'FULL_TIME');
const ld165 = J.jobPostingJsonLd(
  {
    ...base,
    title: title165,
    body: body165,
    validThrough: '2027-01-06',
    amount: '급식비 160,000원 + 위험수당 70,000원',
    target: '위생분야 건강진단 적격자인 자',
  },
  TODAY,
);
assert.equal(ld165.employmentType, 'FULL_TIME');

// ── 1187166: 시민도서관 일본어 전문가 — 기간제 근로자, 무기계약직 대상 아님 → TEMPORARY ─
const title166 = '시민도서관 고문헌실 일본어 전문가 1명 — 월 2,144,500원, 12.28. 10:00 마감';
const body166 =
  "<p>‘기간제 및 단시간근로자 보호 등에 관한 법률’ 제4조 제1항에 의한 기간제 근로자로 무기계약직 대상 아님</p><p>계약기간: 2027. 1. 1.~2027. 12. 31.(12개월)</p><p>주 40시간 근무</p>";
assert.equal(J.employmentTypeOf(body166), 'TEMPORARY', '법률 이름의 "단시간근로자"를 시간제로 읽지 않는다');
const ld166 = J.jobPostingJsonLd(
  { ...base, title: title166, body: body166, validThrough: '2026-12-28', amount: '명절휴가비 설·추석 각 1,072,250원' },
  TODAY,
);
assert.equal(ld166.employmentType, 'TEMPORARY');

// 무기계약 단어가 없는 기간제(기존 동작 유지)
assert.equal(J.employmentTypeOf('기간제 교원 채용 공고'), 'TEMPORARY');
assert.equal(J.employmentTypeOf('정규직 교사 채용'), 'FULL_TIME');
assert.equal(J.employmentTypeOf('2027년 부산체육고등학교 수영장 안내원, 안전요원'), null);

// ── 1187173: 부산삼육초 방과후 강사 — "40,000원/명"·"40,000원/시" 형식 급여 ────────
const pay173 = J.baseSalaryOf('영어 40,000원/명 · 음악줄넘기 40,000원/명 · 바이올린 40,000원/시(교시당 40분)');
assert.deepEqual(pay173.value, { '@type': 'QuantitativeValue', value: 40000, unitText: 'HOUR' });
assert.equal(J.baseSalaryOf('영어 40,000/명').value.value, 40000, "'원'이 빠진 표기도 읽는다");
// 너무 작은 값은 급여가 아니다
assert.equal(J.baseSalaryOf('교통비 3,000원/회'), null);
const ld173 = J.jobPostingJsonLd(
  {
    ...base,
    title: '부산삼육초 방과후 강사 모집(영어·음악줄넘기·바이올린) — 12.28. 10:00 마감',
    validThrough: '2026-12-28',
    amount: '영어 40,000원/명 · 음악줄넘기 40,000원/명 · 바이올린 40,000원/시(교시당 40분)',
  },
  TODAY,
);
assert.equal(ld173.baseSalary.value.value, 40000);
assert.equal(ld173.baseSalary.value.unitText, 'HOUR');

console.log('1223-job-posting: ok');
