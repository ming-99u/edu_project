// lib/job-posting.ts — 채용 글 구조화 데이터 (node tests/job-posting.test.cjs)
//
// 2026-12-08 점검
//  1) 기간제·공무직 채용 공고에 JobPosting 이 없어 채용 검색에 잡히지 않았다
//  2) 마감 지난 글·자료형 지침(기간제 맞춤형복지 운영계획 등)은 채용 공고가 아니다
//  3) 원문에서 읽은 모집 기간이 없으면 validThrough 를 만들지 않는다
const assert = require('node:assert/strict');
const { lib } = require('./_load-ts.cjs');

const J = lib('job-posting');
const TODAY = '2026-12-08';

const base = {
  title: '2026학년도 기간제 교원 채용 공고',
  region: '경남',
  district: '창원시',
  organization: '경상남도교육청',
  description: '중학교 기술 교과 기간제 교원을 모집해요.',
  validThrough: '2026-12-20',
  datePosted: '2026-12-01T00:00:00+09:00',
  url: 'https://edu.mmooaa.com/post/gne-job-1',
};

// ── 채용 글 판별 ─────────────────────────────────────────────
assert.equal(J.isJobPosting('2026학년도 기간제 교원 채용 공고'), true);
assert.equal(J.isJobPosting('2027학년도 교육공무직원 공개채용 공고'), true);
assert.equal(J.isJobPosting('2026년 교육공무직원 맞춤형복지제도 운영계획'), false, '운영계획은 채용 공고가 아니다');
assert.equal(J.isJobPosting('기간제교원 인사관리 지침'), false, '지침은 채용 공고가 아니다');
assert.equal(J.isJobPosting('2026년 나눔 장학금 모집 공고'), false, '직종 낱말이 없으면 채용 글이 아니다');
assert.equal(J.isJobPosting('기간제 교원 채용 공고', 'material'), false, '가공 결과가 자료형이면 제외');
assert.equal(J.isJobPosting(''), false);

// ── 마크업 ──────────────────────────────────────────────────
const ld = J.jobPostingJsonLd(base, TODAY);
assert.equal(ld['@type'], 'JobPosting');
assert.equal(ld.title, base.title);
assert.equal(ld.validThrough, '2026-12-20', '모집 마감일이 그대로 들어간다');
assert.equal(ld.datePosted, '2026-12-01', '날짜만 남긴다');
assert.equal(ld.hiringOrganization.name, '경상남도교육청');
assert.equal(ld.jobLocation.address.addressRegion, '경남');
assert.equal(ld.jobLocation.address.addressLocality, '창원시');
assert.equal(ld.jobLocation.address.addressCountry, 'KR');
assert.match(String(ld['@id']), /#job$/, '본문 노드와 id 가 겹치지 않는다');

// 마감 지난 글 — 구글 채용 가이드 위반이라 넣지 않는다
assert.equal(J.jobPostingJsonLd({ ...base, validThrough: '2026-12-01' }, TODAY), null);
assert.equal(J.jobPostingJsonLd({ ...base, validThrough: '2026-12-08' }, TODAY)['@type'], 'JobPosting', '오늘 마감은 남긴다');

// 기간을 못 읽은 글 — validThrough 를 지어내지 않는다
assert.equal(J.jobPostingJsonLd({ ...base, validThrough: null }, TODAY), null);
assert.equal(J.jobPostingJsonLd({ ...base, validThrough: '기간 확인' }, TODAY), null);

// 게시일을 모르면 JobPosting 필수값이 비므로 마크업하지 않는다
assert.equal(J.jobPostingJsonLd({ ...base, datePosted: null }, TODAY), null);

// 채용 글이 아닌 글
assert.equal(J.jobPostingJsonLd({ ...base, title: '2026년 공무원 맞춤형복지제도 운영계획' }, TODAY), null);

// 지역을 모르면 국가만 — 없는 지역 이름을 만들지 않는다
const noArea = J.jobPostingJsonLd({ ...base, region: null, district: null }, TODAY);
assert.equal(noArea.jobLocation.address.addressRegion, undefined);
assert.equal(noArea.jobLocation.address.addressCountry, 'KR');

// ── 2026-12-11: 오늘 새 채용 4건 중 2건에 JobPosting 이 없었다 ─────────────────
// 1186170 "…방과후학교 개인위탁 외부강사 모집" — '모집' 단독이 JOB_ACTION 에 없었다
assert.equal(J.isJobPosting('2026학년도 부산한별학교 겨울방학 중 방과후학교 개인위탁 외부강사 모집'), true, "'모집' 단독도 채용 낱말이다");
// 1186160 "2027년 부산체육고등학교 수영장 안내원, 안전요원" — 모집 낱말도, 직종 목록에 있는 낱말도 없다
assert.equal(J.isJobPosting('2027년 부산체육고등학교 수영장 안내원, 안전요원'), false, '일반 게시판이면 채용 글인지 알 수 없다');
assert.equal(
  J.isJobPosting('2027년 부산체육고등학교 수영장 안내원, 안전요원', 'notice', { sourceCode: 'pen_job' }),
  true,
  '채용 게시판(부산 학교인력채용) 글은 직종만 적어도 채용 공고다',
);
assert.equal(
  J.isJobPosting('2026년 교육공무직원 맞춤형복지제도 운영계획', 'material', { sourceCode: 'pen_job' }),
  false,
  '채용 게시판이어도 자료형(운영계획)은 제외',
);

// 마크업까지 — 마감일·게시일이 있으면 JobPosting 이 생긴다
const boardJob = J.jobPostingJsonLd(
  { ...base, title: '2027년 부산체육고등학교 수영장 안내원, 안전요원', sourceCode: 'pen_job' },
  TODAY,
);
assert.equal(boardJob['@type'], 'JobPosting');
assert.equal(boardJob.title, '2027년 부산체육고등학교 수영장 안내원, 안전요원');
assert.equal(J.jobPostingJsonLd({ ...base, title: '2027년 부산체육고등학교 수영장 안내원, 안전요원' }, TODAY), null, '소스 코드 없이는 예전처럼 제외');

// ── 2026-12-12: 고용주(hiringOrganization)는 교육청이 아니라 실제 채용 학교 ──────────
// 라이브: 제목 "2027년 부산체육고등학교 수영장 안내원, 안전요원" 인데 hiringOrganization 은 "부산광역시교육청"
assert.equal(J.hiringOrgName('2027년 부산체육고등학교 수영장 안내원, 안전요원'), '부산체육고등학교');
assert.equal(J.hiringOrgName('2027학년도 대명여자고등학교 기간제교사 및 시간강사 채용'), '대명여자고등학교');
assert.equal(J.hiringOrgName('2027학년도 남성여자고등학교 시간강사 채용'), '남성여자고등학교');
// 띄어쓰기 없이 연도가 붙은 제목 — "2026학년도부산맹학교 …"
assert.equal(
  J.hiringOrgName('2026학년도부산맹학교 방학 중 기간제 돌봄전담사(초단시간 근로자) 채용'),
  '부산맹학교',
  '연도 표기가 학교명에 붙어도 이름만 남긴다',
);
assert.equal(J.hiringOrgName('2027년 북부교육지원청 시설관리실무사 채용'), '북부교육지원청');
// 제목에 없으면 본문에서 (첫 8,000자 안의 학교명)
assert.equal(
  J.hiringOrgName('2026학년도 기간제 교원 채용 공고', '<p>채용권자는 지산고등학교장입니다.</p>', '부산광역시교육청'),
  '지산고등학교',
);
// 못 찾으면 지금처럼 담당 기관 — 원문에 없는 이름을 만들지 않는다
assert.equal(J.hiringOrgName('2026학년도 기간제 교원 채용 공고', null, '경상남도교육청'), '경상남도교육청');
assert.equal(J.hiringOrgName('기간제 교원 채용 공고'), '교육청');

const schoolJob = J.jobPostingJsonLd(
  { ...base, title: '2027년 부산체육고등학교 수영장 안내원, 안전요원', sourceCode: 'pen_job' },
  TODAY,
);
assert.equal(schoolJob.hiringOrganization.name, '부산체육고등학교', '구조화 데이터의 고용주가 학교다');

// ── 2026-12-17: 요약 제목(guide.headline)·identifier·directApply ─────────────
const longTitle =
  '2027학년도 대동고등학교 기간제 교사 채용 공고[수학,지리,일반사회·윤리 ·공통사회,화학,지구과학,체육,음악,정보,특수,영어(육아휴직 대체)]';
const headed = J.jobPostingJsonLd(
  { ...base, title: longTitle, headline: '2027학년도 대동고등학교 기간제 교사 채용', sourceId: 'pen-job-1186648' },
  TODAY,
);
assert.equal(headed.title, '2027학년도 대동고등학교 기간제 교사 채용', 'JobPosting.title 은 guide.headline 을 먼저 쓴다');
assert.equal(headed.identifier['@type'], 'PropertyValue');
assert.equal(headed.identifier.value, 'pen-job-1186648', '출처 공고 번호가 identifier.value 에 들어간다');
assert.equal(headed.identifier.name, '대동고등학교');
assert.equal(headed.directApply, false, '이 사이트는 직접 접수하지 않는다');
// headline 이 없으면 예전처럼 원문 제목 그대로
assert.equal(J.jobPostingJsonLd({ ...base, title: longTitle }, TODAY).title, longTitle);
assert.equal(J.jobPostingJsonLd({ ...base }, TODAY).identifier, undefined, '원문 ID 가 없으면 identifier 를 지어내지 않는다');

// ── '얼마' 칸 금액 가드 ────────────────────────────────────
const G = lib('program-guide');
assert.equal(G.saneAmountText('지원금액 월 30만원'), '지원금액 월 30만원');
// 만·억이 붙은 금액도 정상 — 실제 라이브 값(jbe-budget·cbe-labor)
assert.equal(G.saneAmountText('최고 5천만원, 이자율 연 0.5% · 26억 5천만원(예정)'), '최고 5천만원, 이자율 연 0.5% · 26억 5천만원(예정)');
assert.equal(G.saneAmountText('시급 12,177원'), '시급 12,177원');
assert.equal(G.saneAmountText('1억 5천만원'), '1억 5천만원');
assert.equal(G.saneAmountText('급식비 월 만원15 월 만원16 원 인상10,000'), '', '표 칸이 뒤집힌 값');
assert.equal(G.saneAmountText('없음'), '');
// 2026-12-10: 휴가 일수(5~25일)는 '얼마' 칸의 값이다 — 다만 날짜를 금액으로 읽지 않는다
assert.equal(G.saneAmountText('5~25일'), '5~25일', '장기재직휴가 부여일수');
assert.equal(G.saneAmountText('재직기간 5년 이상 10년 미만 25일'), '재직기간 5년 이상 10년 미만 25일');
assert.equal(G.saneAmountText('2026년 12월 9일'), '', '날짜의 일은 일수가 아니다');
assert.equal(G.saneAmountText('2026. 12. 9. ~ 2026. 12. 20.'), '', '기간도 금액이 아니다');
assert.equal(G.displayAmountText('급식비 월 만원15 원 인상10,000'), '원문 확인');
assert.equal(G.displayAmountText(''), '', '값이 아예 없으면 줄을 그리지 않는다');
assert.equal(
  G.parseGuide({ doc_type: 'notice', quick: { who: '교원', amount: '월 만원15 원 인상10,000', when: '12월 20일까지' } }).quick.amount,
  '원문 확인',
  '이미 저장된 깨진 값도 화면에서 걸러진다',
);

// ── 2026-12-15: 급여·고용형태·근무시간(baseSalary·employmentType·workHours) ────────────
// 라이브: 페이지엔 "월급 1,200,000원 · 주 20시간(1일 4시간)" 이 보이는데 JSON-LD 엔 없었다.
const pay = J.baseSalaryOf('월 기본급 2,144,500원 + 급식비 160,000원 + 명절휴가비 연 2회 각 1,072,250원');
assert.deepEqual(pay, { '@type': 'MonetaryAmount', currency: 'KRW', value: { '@type': 'QuantitativeValue', value: 2144500, unitText: 'MONTH' } });
assert.equal(J.baseSalaryOf('월급 1,200,000원(주휴 등 모든 수당 포함)').value.value, 1200000);
assert.deepEqual(J.baseSalaryOf('주당 수업시수 × 17주 × 시간당 36,000원 (영어 주 7시간)').value, {
  '@type': 'QuantitativeValue',
  value: 36000,
  unitText: 'HOUR',
});
// 원 단위가 아닌 금액(만원)·수당은 급여로 만들지 않는다
assert.equal(J.baseSalaryOf('연봉 3,600만원'), null);
assert.equal(J.baseSalaryOf('교통비 5만원 지원'), null);
assert.equal(J.baseSalaryOf('2026년 12월 31일까지 500,000원 상당'), null);
assert.equal(J.baseSalaryOf(''), null);

assert.equal(J.employmentTypeOf('2027년 부산혜남학교 기간제 시설관리실무원(공무원 결원 대체) 채용'), 'TEMPORARY');
assert.equal(J.employmentTypeOf('2027학년도 남성여자고등학교 시간강사 채용'), 'PART_TIME');
assert.equal(J.employmentTypeOf('2027년 부산삼육초 과학실무원 채용', '월급 1,200,000원. 주 20시간(1일 4시간)'), 'PART_TIME', '주 20시간은 시간제');
assert.equal(J.employmentTypeOf('2027년 기간제 교원 채용', '주 40시간 근무'), 'TEMPORARY', '주 40시간은 전일제 기준 — 시간제가 아니다');
assert.equal(J.employmentTypeOf('정규직 교사 채용'), 'FULL_TIME');
assert.equal(J.employmentTypeOf('2027년 부산체육고등학교 수영장 안내원, 안전요원'), null, '낱말이 없으면 비운다');

assert.equal(J.workHoursOf('주 20시간(1일 4시간), 방학 중 비근무'), '주 20시간, 1일 4시간');
assert.equal(J.workHoursOf('주 5일 근무, 주 40시간'), '주 40시간, 주 5일');
assert.equal(J.workHoursOf('평일 09:00~16:00 방문 접수'), null, '접수 창구 시각은 근무시간이 아니다');

const payJob = J.jobPostingJsonLd(
  {
    ...base,
    title: '2027년 부산혜남학교 기간제 시설관리실무원(공무원 결원 대체) 채용',
    sourceCode: 'pen_job',
    amount: '월 기본급 2,144,500원 + 급식비 160,000원',
    target: '주 40시간 근무, 만 50세 이상 우선',
  },
  TODAY,
);
assert.equal(payJob.baseSalary.value.value, 2144500);
assert.equal(payJob.employmentType, 'TEMPORARY');
assert.equal(payJob.workHours, '주 40시간');
// 값이 없으면 칸 자체가 없다 — 없는 급여·고용형태를 만들지 않는다
const plainJob = J.jobPostingJsonLd(
  { ...base, title: '2027년 부산체육고등학교 수영장 안내원, 안전요원', sourceCode: 'pen_job' },
  TODAY,
);
assert.equal('baseSalary' in plainJob, false);
assert.equal('employmentType' in plainJob, false);
assert.equal('workHours' in plainJob, false);

// ── 2026-12-20: 1186920 — 본문에는 기관명이 없고 요약문(description)에만 있는 경우 ──────
// 라이브: 본문(content_html 282자)에는 '놀이마루'만 있고, "부산광역시교육청학생예술문화회관 놀이마루가 …"
// 문장은 화면 요약문에만 있어 hiringOrganization 이 "부산광역시교육청"(fallback)으로 떨어졌다.
const bodyNoOrg = [
  '<p>2027년 놀이마루 주차관리 자원봉사자를 다음과 같이 모집합니다.</p>',
  '<p>가. 원서접수: 2026.12. 22.(화) 10:00~ 12. 26.(토) 10:00</p>',
  '<p>나. 서류심사(예정): 2026. 12. 26.(토) 14:00 놀이마루 1층 운영실</p>',
  '<p>다. 면접심사(예정): 2026. 12. 29.(화) 10:00 놀이마루 1층 회의실</p>',
  '<p>라. 최종합격자발표(예정): 2026. 12. 31.(목) 10:00(예정)</p>',
  '<p>마. 세부내용: 공고문 참조</p>',
].join('\n');
const summary1186920 =
  '부산광역시교육청학생예술문화회관 놀이마루가 2027년 주차장 차량 관리를 맡을 자원봉사자 1명을 모집합니다. ' +
  '2027.1.1.~12.31. 매주 화~토 08:30~12:30 무보수로 활동하고 봉사활동실비로 소정의 교통비 등을 지원합니다.';
assert.equal(
  J.hiringOrgName('2027년 놀이마루 주차관리 자원봉사자 모집', bodyNoOrg, '부산광역시교육청', summary1186920),
  '부산광역시교육청학생예술문화회관',
  '본문에 기관명이 없으면 요약문에서 채용 기관을 찾는다',
);
// 본문에 학교가 있으면 요약문보다 본문을 먼저 쓴다
assert.equal(
  J.hiringOrgName('2026학년도 기간제 교원 채용 공고', '<p>채용권자는 지산고등학교장입니다.</p>', '부산광역시교육청', summary1186920),
  '지산고등학교',
  '요약문보다 본문의 학교명이 먼저다',
);
// 제목·본문·요약문 어디에도 없으면 지금처럼 담당 기관
assert.equal(
  J.hiringOrgName('2027년 놀이마루 주차관리 자원봉사자 모집', bodyNoOrg, '부산광역시교육청', '주차장 차량 관리를 맡을 봉사자 1명을 모집합니다.'),
  '부산광역시교육청',
  '요약문에도 기관명이 없으면 fallback',
);
const ld1186920 = J.jobPostingJsonLd(
  {
    title: '2027년 놀이마루 주차관리 자원봉사자 모집',
    headline: '2027년 놀이마루 주차관리 자원봉사자 모집',
    sourceId: 'pen-job-1186920',
    region: '부산',
    organization: '부산광역시교육청',
    body: bodyNoOrg,
    description: summary1186920,
    validThrough: '2026-12-26',
    datePosted: '2026-12-19T22:08:35+00:00',
    url: 'https://edu.mmooaa.com/post/pen-job-1186920',
    sourceCode: 'pen_job',
  },
  TODAY,
);
assert.equal(ld1186920.hiringOrganization.name, '부산광역시교육청학생예술문화회관', '1186920 고용주가 요약문의 기관명으로 채워진다');
assert.equal(ld1186920.identifier.name, '부산광역시교육청학생예술문화회관');

// ── 2026-12-22: 자유학기 개인위탁·강사 공고 4건 — 급여·고용형태가 비어 있었다 ────────────
// 라이브 JSON-LD: 1187050("시간당(45분) 35,000원")·1187064("1차시당 30,000원") baseSalary 없음,
// 1187050·1187064·1187061·1187063(개인위탁·전공실기강사·스포츠클럽강사) employmentType 없음.
// 값은 라이브 페이지의 '얼마'·'누가' 칸과 요약 제목(guide.headline) 그대로다.
const jobBase = {
  ...base,
  sourceCode: 'pen_job',
  validThrough: '2026-12-24',
  datePosted: '2026-12-21T22:12:46+00:00',
};

// 급여 파서 — 괄호 낀 '시간당(45분)'·'차시당' 표현
assert.deepEqual(J.baseSalaryOf('강사료 시간당(45분) 35,000원 · 주당 2시간, 총 34시간').value, {
  '@type': 'QuantitativeValue',
  value: 35000,
  unitText: 'HOUR',
});
assert.deepEqual(J.baseSalaryOf('1차시당 30,000원(45분 수업) · 주 2차시(목 6~7교시)').value, {
  '@type': 'QuantitativeValue',
  value: 30000,
  unitText: 'HOUR',
});
assert.equal(J.baseSalaryOf('차시당 25,000원').value.value, 25000);
// 보수가 원문에 없는 글 — 지어내지 않는다(1187061)
assert.equal(J.baseSalaryOf('보수는 원문에 기재되어 있지 않음 · 근무시간은 수업에 따라 다르며 주당 2시간 내외'), null);
// 예전에 잡히던 급여는 그대로
assert.equal(J.baseSalaryOf('월급제(시간당 30,000원) · 주당 4시간(매주 화요일 1~4교시)').value.value, 30000);
assert.equal(J.baseSalaryOf('월급제 기본급 2,144,500원 + 급식비 160,000원').value.value, 2144500);

const j1187050 = J.jobPostingJsonLd(
  {
    ...jobBase,
    title: '2027학년도 자유학기제 프로그램 개인위탁 운영자 모집(일광중)',
    headline: '일광중 자유학기 주제선택 개인위탁 4명 — 시간당 35,000원, 12.24. 16:00 마감',
    description: '부산 일광중학교가 2027학년도 자유학기 주제선택 프로그램 개인위탁 운영자 4명을 모집합니다.',
    amount: '강사료 시간당(45분) 35,000원 · 주당 2시간, 총 34시간',
    target: '해당 분야에 전문 능력이 있거나 자격증을 가진 자',
    sourceId: 'pen-job-1187050',
    url: 'https://edu.mmooaa.com/post/pen-job-1187050',
  },
  TODAY,
);
assert.equal(j1187050.baseSalary.value.value, 35000, '1187050 — 시간당(45분) 35,000원');
assert.equal(j1187050.baseSalary.value.unitText, 'HOUR');
assert.equal(j1187050.employmentType, 'PART_TIME', '1187050 — 개인위탁 운영자는 시간제');
assert.equal(j1187050.workHours, '주당 2시간');

const j1187064 = J.jobPostingJsonLd(
  {
    ...jobBase,
    title: '2027학년도 부산예술중학교 자유학기제 프로그램 개인 위탁 운영자(강사) 채용',
    headline: '부산예술중 자유학기 개인위탁 7명 — 1차시당 30,000원, 12.24. 16:00 마감',
    description: '부산예술중학교가 2027학년도 자유학기 활동 프로그램 개인위탁 운영자를 모집합니다.',
    amount: '1차시당 30,000원(45분 수업) · 주 2차시(목 6~7교시) · 국악 1명·피아노듀오 1명·중창 1명·챔버오케스트라 1명·애니메이션 3명',
    target: '해당 분야에 전문 능력 있거나 자격증을 가진 자',
    sourceId: 'pen-job-1187064',
    url: 'https://edu.mmooaa.com/post/pen-job-1187064',
  },
  TODAY,
);
assert.equal(j1187064.baseSalary.value.value, 30000, '1187064 — 1차시당 30,000원');
assert.equal(j1187064.baseSalary.value.unitText, 'HOUR');
assert.equal(j1187064.employmentType, 'PART_TIME', '1187064 — 개인위탁은 시간제');

const j1187061 = J.jobPostingJsonLd(
  {
    ...jobBase,
    title: '2027학년도 부산예술중학교 1차 계약제교원 선발 공고(전공실기강사-음악,미술)',
    headline: '부산예술중 전공실기강사 — 음악 1명·미술 3명, 주당 2시간 내외, 12.24. 16:00 마감',
    description: '부산예술중학교가 2027학년도 1차 계약제교원으로 음악전공실기 1명, 미술전공실기 3명을 모집합니다.',
    amount: '보수는 원문에 기재되어 있지 않음 · 근무시간은 수업에 따라 다르며 주당 2시간 내외',
    target: '전공과목 4년제 대학·대학원 졸업자',
    sourceId: 'pen-job-1187061',
    url: 'https://edu.mmooaa.com/post/pen-job-1187061',
  },
  TODAY,
);
assert.equal('baseSalary' in j1187061, false, '1187061 — 보수가 원문에 없으면 baseSalary 를 만들지 않는다');
assert.equal(j1187061.employmentType, 'PART_TIME', '1187061 — 전공실기강사·주당 2시간');
assert.equal(j1187061.workHours, '주당 2시간');

const j1187063 = J.jobPostingJsonLd(
  {
    ...jobBase,
    title: '2027학년도 부산예술중학교 계약제교원 선발 공고(스포츠클럽 배드민턴,방송댄스)',
    headline: '부산예술중 스포츠클럽강사 배드민턴·방송댄스 각 1명 — 시간당 30,000원, 12.24. 16:00 마감',
    description: '부산예술중학교가 2027학년도 스포츠클럽강사로 배드민턴 1명, 방송댄스 1명을 모집합니다.',
    amount: '월급제(시간당 30,000원) · 주당 4시간(매주 화요일 1~4교시)',
    target: '내국인으로 체육지도자, 체육 정교사 자격증 소지자 등',
    sourceId: 'pen-job-1187063',
    url: 'https://edu.mmooaa.com/post/pen-job-1187063',
  },
  TODAY,
);
assert.equal(j1187063.baseSalary.value.value, 30000);
assert.equal(j1187063.employmentType, 'PART_TIME', '1187063 — 스포츠클럽강사·주당 4시간');
assert.equal(j1187063.workHours, '주당 4시간');

// 기존 고용형태 — 계약제·기간제 교원은 그대로 TEMPORARY
assert.equal(
  J.employmentTypeOf('부일전자디자인고 기간제교사 — 디자인(미술) 3명·정보컴퓨터 1명, 12.28. 17:00 마감', '해당 과목 중등학교 교원자격증 소지자'),
  'TEMPORARY',
);
assert.equal(
  J.employmentTypeOf('2027학년도 부산예술중학교 1차 계약제교원 선발 공고(전공실기강사-음악,미술)'),
  'PART_TIME',
  '전공실기강사는 계약제교원이어도 주당 2시간 시간제',
);
assert.equal(J.employmentTypeOf('주당 5시간 영어 강사 채용'), 'PART_TIME', '주당 N시간(공백 없음)도 시간제로 읽는다');

console.log('job-posting: ok');
