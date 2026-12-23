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

// ── 2026-12-23 후속: 실제 라이브 구조(게시판 본문에는 단서 없음 + 해설·첨부 발췌에만 계약 형태) ──
// 라이브(https://edu.mmooaa.com/post/pen-job-1187165, 1187166) 재검증:
//   1187165 content_html 에는 "교육공무직원"만 있어 TEMPORARY 로 나갔고,
//   1187166 content_html 에는 고용형태 낱말이 없어 employmentType 이 빠졌다.
//   실제 근거("무기계약 확정", "기간제 근로자·무기계약직 대상 아님")는 해설(실무 체크포인트·FAQ)과
//   첨부 발췌(guide.attachmentExcerpt)에만 있다.

// 라이브 content_html 그대로
const BODY_165_LIVE = [
  '<p>2026학년도 동성초등학교(사립) 교육공무직원(조리실무사)을 다음과 같이 채용하고자 합니다.</p>',
  '<p>1. 채용인원 : 총 1명</p>',
  '<p>2. 계약기간 : 채용일로부터 ~ 정년퇴직일까지</p>',
  '<p>자세한 사항은 첨부 파일을 확인하시기 바랍니다.</p>',
].join('\n');
const BODY_166_LIVE = [
  '<p>시민도서관에서 고문헌 보존 및 전문서비스 제공을 위한 2027년도 고문헌실 운영 전문인력(일본어 전문가)을 다음과 같이 채용하고자 하오니,</p>',
  '<p>해당 자격을 가진 분들의 많은 지원을 바랍니다.</p>',
  '<p>가. 채용분야: 고문헌실 운영 전문인력(일본어 전문가)</p>',
  '<p>나. 채용인원: 1명</p>',
  '<p>다. 채용기간: 2027. 1. 1.~12. 31.(12개월)</p>',
  '<p>라. 근무형태: 주 5일(1일 8시간, 주40시간)</p>',
  '<p>마. 업무내용: 광복전일서 해제작업 및 해제집 발간, 고문헌실 운영 등</p>',
  '<p>바. 접수기간: 2026. 12. 23.(수) 9시~12. 28.(월) 10시</p>',
  '<p>사. 문의처: 시민도서관 장서개발과(051-810-8249)</p>',
].join('\n');

// 1187165 — 화면 해설(‘한눈에 보기’·실무 체크포인트 6단계·FAQ 5개)과 첨부 발췌
const GUIDE_165 = {
  headline: '동성초(사립) 조리실무사 1명 — 월 2,144,500원, 2027.1.6. 11:00 마감',
  docType: 'notice',
  quick: {
    who: '지방공무원법 결격·성범죄 경력 이상이 없고 위생분야 건강진단 적격자인 자(단체급식 유경험자·장애인 우대)',
    amount: '기본급 월 2,144,500원 + 급식비 160,000원 + 위험수당 70,000원(2026학년도 기준)',
    when: '접수 2026.12.23.~2027.1.6. 11:00(평일 09:00~16:00) · 서류 발표 1.6. 14:00 · 면접 1.7. 10:00',
    where: '동성초등학교 2층 행정실(부산 부산진구 동성로 26) 본인 직접 방문만 · 문의 803-8987(내선 120·904)',
  },
  attachmentExcerpt:
    '동성초등학교 공고 제 2026 – 31호 2026학년도 동성초등학교(사립) 교육공무직원(조리실무사) 채용 공고 동성초등학교에서 학교 급식 업무를 담당할 조리실무사 채용계획을 다음과 같이 공고합니다. ' +
    '근로조건 채용일로부터 3개월간 수습기간을 두며, 수습기간 종료 전 수습평가 및 인사위원회 심의, 의결을 거쳐 무기계약 확정 또는 근로계약 해지할 수 있음 ' +
    '근무 형태 : 방학 중 비근무(주40시간, 1일 8시간, ※방학기간에는 무급)',
  faq: [
    {
      q: '무슨 일을 하나요?',
      a: '동성초등학교(부산진구 동성로 26) 급식실 조리 업무 및 청소, 기타 학교 업무분장에 따른 업무입니다. 계약은 채용일부터 정년퇴직일까지이고, 채용일로부터 3개월 수습기간 후 수습평가·인사위원회 심의로 무기계약 확정 또는 계약 해지를 정합니다.',
    },
    { q: '보수는 얼마인가요?', a: '2026학년도 기준 기본급 월 2,144,500원, 급식비 160,000원, 위험수당 70,000원입니다.' },
    { q: '근무시간과 방학은?', a: '주 40시간, 1일 8시간이며 근무시간은 07:30~15:30(유급 휴게 30분 포함)입니다. 방학 중에는 비근무이고 그 기간은 무급입니다.' },
    { q: '전형 일정은?', a: '1차 서류심사 합격자는 2027.1.6. 14시 이후 개별 통보, 면접은 1.7. 10:00, 최종합격자는 1.7. 15시 이후 개별 통보합니다.' },
    { q: '제출서류와 문의처는?', a: '접수 시 응시원서·자기소개서·개인정보동의서와 해당자 경력증명서·자격증·복지카드 사본을 냅니다.' },
  ],
  practice: {
    approvalPath: 'school',
    approvalNote: '동성초등학교(학교법인 인산학원)가 서류심사·면접으로 채용합니다. 지원자가 2층 행정실로 직접 방문 접수합니다.',
    steps: [
      { n: 1, actor: '지원자', action: '응시원서·자기소개서·개인정보동의서를 동성초 2층 행정실로 직접 제출한다', system: '', note: '12.23.~2027.1.6. 11:00, 평일 09:00~16:00, 우편·인터넷 불가' },
      { n: 2, actor: '동성초', action: '2027.1.6. 14시 이후 1차 서류심사 합격자를 개별 통보한다', system: '', note: '응시원서·자기소개서·자격증·경력 등 서면심사' },
      { n: 3, actor: '지원자', action: '2027.1.7. 10:00 면접심사에 참석한다', system: '', note: '인성·전문성·자세·책임성 등 종합 평가' },
      { n: 4, actor: '동성초', action: '2027.1.7. 15시 이후 최종합격자를 개별 통보한다', system: '', note: '포기·결격 시 차순위자 선정' },
      { n: 5, actor: '최종합격자', action: '주민등록등본·건강진단서·성범죄 조회 동의서·통장사본·채용신체검사서·잠복결핵검진서를 낸다', system: '', note: '잠복결핵검진 결과서는 양성·음성 무관 필수' },
      { n: 6, actor: '최종합격자', action: '3개월 수습기간 후 수습평가·인사위원회 심의로 무기계약 확정 여부를 정한다', system: '', note: '근무태도 불량 등 사유 있으면 2개월 미만이라도 수습평가 가능' },
    ],
    docs: [],
    systems: [],
    basis: [],
    season: null,
    confidence: 'low',
  },
};

// 1187166 — 실무 체크포인트 6단계 비고와 첨부 발췌에만 "무기계약직 대상 아님"이 있다
const GUIDE_166 = {
  headline: '시민도서관 고문헌실 일본어 전문가 1명 — 월 2,144,500원, 12.28. 10:00 마감',
  docType: 'notice',
  quick: {
    who: '일본어 고문헌 해제가 가능한 일본문학 등 관련 전공 박사학위 이상 소지자(취업규칙 제18조 결격사유 없는 자)',
    amount: '월 기본급 2,144,500원 + 급식비 160,000원 + 명절휴가비 설·추석 각 1,072,250원 + 정기상여금 7월·12월 각 500,000원',
    when: '계약 2027.1.1.~12.31.(12개월) · 접수 2026.12.23. 09:00~12.28. 10:00 · 면접 12.30. 10:30 · 발표 12.30. 17:00',
    where: '이메일 siminlib@korea.kr · 등기우편·방문: 시민도서관 장서개발과(부산진구 월드컵대로 462) · 문의 051-810-8249',
  },
  attachmentExcerpt:
    '부산광역시립시민도서관 공고 제2026-44호 2027년도 부산광역시립시민도서관 고문헌실 운영 전문인력(일본어 전문가) 채용 공고(긴급) ' +
    '부산광역시립시민도서관 교육공무직원[고문헌실 운영 전문인력(일본어 전문가)] 채용계획을 다음과 같이 공고합니다. ' +
    '‘기간제 및 단시간근로자 보호 등에 관한 법률’ 제4조 제1항에 의한 기간제 근로자로 무기계약직 대상 아님 ' +
    '2. 계약기간: 2027. 1. 1.~2027. 12. 31.(12개월)',
  faq: [
    { q: '무슨 일을 하나요?', a: '고문헌실 운영 전문인력(일본어 전문가) 1명으로 광복전일서 해제 작업 및 해제집 발간, 고문헌실 관리·운영, 자료 관리 등을 합니다.' },
    { q: '보수와 근무조건은?', a: '월급제로 기본급 2,144,500원, 급식비 160,000원, 명절휴가비 설·추석 각 1,072,250원, 정기상여금 7월·12월 각 500,000원입니다. 주 5일(1일 8시간, 주 40시간, 격주 주말 순환근무)이며 계약기간은 2027.1.1.~12.31.입니다.' },
    { q: '전형 방법은?', a: '1차 서류심사 30점과 2차 면접심사 70점을 합산합니다.' },
    { q: '일정은?', a: '접수 2026.12.23. 09:00~12.28. 10:00, 서류 합격자 발표 12.28. 17:00 예정, 면접 12.30. 10:30 예정, 최종 합격자 발표 12.30. 17:00 예정입니다.' },
    { q: '어디로 접수하나요?', a: '전자우편 siminlib@korea.kr, 등기우편, 방문 중 한 방법으로 냅니다. 문의는 051-810-8249입니다.' },
  ],
  practice: {
    approvalPath: 'office',
    approvalNote: '부산광역시립시민도서관 장서개발과가 서류심사·면접을 거쳐 채용합니다. 지원자가 장서개발과로 접수합니다.',
    steps: [
      { n: 1, actor: '지원자', action: '응시원서·자기소개서·박사학위증명서 사본 등을 이메일·등기우편·방문 중 한 방법으로 제출한다', system: '', note: '12.23. 09:00~12.28. 10:00, 이메일·등기 제출자는 접수 확인 전화' },
      { n: 2, actor: '시민도서관', action: '12.28. 17:00 서류 합격자를 개별 통보한다', system: '', note: '서류심사 30점, 고득점순 3배수 선정' },
      { n: 3, actor: '지원자', action: '12.30. 10:30 시민도서관에서 면접심사에 참석한다', system: '', note: '면접심사 70점, 업무이해도·조직적응력·책임감·근면성' },
      { n: 4, actor: '시민도서관', action: '12.30. 17:00 최종합격자를 개별 통보한다', system: '', note: '동점 시 면접점수·서류점수·업무이해도 순' },
      { n: 5, actor: '최종합격자', action: '채용 확정 후 주민등록등본·채용신체검사서·범죄 조회 동의서 등을 낸다', system: '', note: '채용신체검사서는 최초 근무일 기준 1년 이내' },
      { n: 6, actor: '최종합격자', action: '2027.1.1.부터 고문헌실 운영 전문인력으로 근무한다', system: '', note: '계약 2027.1.1.~12.31.(12개월), 무기계약직 대상 아님' },
    ],
    docs: [],
    systems: [],
    basis: [],
    season: null,
    confidence: 'low',
  },
};

// 원인 재현 — content_html 만 보면 1187165 는 "교육공무직원"에 걸려 TEMPORARY, 1187166 은 null
assert.equal(J.employmentTypeOf(BODY_165_LIVE), 'TEMPORARY', '라이브 1187165 본문만 보면 교육공무직원→공무직에 걸린다');
assert.equal(J.employmentTypeOf(BODY_166_LIVE), null, '라이브 1187166 본문에는 고용형태 단서가 없다');
// 화면 칸(제목·누가·얼마)에도 단서가 없다
assert.equal(
  J.employmentTypeOf(
    GUIDE_165.headline,
    GUIDE_165.quick.who,
    GUIDE_165.quick.amount,
  ),
  null,
);
assert.equal(
  J.employmentTypeOf(GUIDE_166.headline, GUIDE_166.quick.who, GUIDE_166.quick.amount),
  null,
);

// 해설·첨부 발췌를 펴면 근거가 잡힌다
const guideText165 = J.guideTextOf(GUIDE_165);
const guideText166 = J.guideTextOf(GUIDE_166);
assert.ok(guideText165.includes('무기계약 확정'), '1187165 해설 텍스트에 무기계약 문구');
assert.ok(!guideText165.includes('기간제 근로자'), '1187165 해설에는 기간제 근로자가 없다');
assert.ok(guideText166.includes('무기계약직 대상 아님'), '1187166 해설 텍스트에 무기계약직 대상 아님');
assert.equal(J.employmentTypeOf(guideText165), 'FULL_TIME', '1187165 해설만으로 FULL_TIME');
assert.equal(
  J.employmentTypeOf(guideText166),
  'TEMPORARY',
  '1187166 해설만으로 TEMPORARY — 법률 이름 속 "단시간근로자"는 시간제로 읽지 않는다',
);
// 우선순위: "교육공무직원"(공무직→TEMPORARY)과 "무기계약"이 함께 있어도 FULL_TIME 이 먼저다
assert.equal(
  J.employmentTypeOf('2026학년도 동성초등학교(사립) 교육공무직원(조리실무사) 채용', guideText165),
  'FULL_TIME',
  '1187165 — 교육공무직원이 무기계약보다 먼저 걸리지 않는다',
);
assert.equal(
  J.employmentTypeOf('무기계약직 대상 아님인 기간제 근로자'),
  'TEMPORARY',
  '"무기계약직 대상 아님"은 무기계약(FULL_TIME)이 아니라 TEMPORARY',
);

// jobPostingJsonLd 전체 — guide 없이(수정 전)와 guide 를 넘긴 뒤(수정 후)
const ld165Live = J.jobPostingJsonLd(
  {
    region: '부산',
    organization: '부산광역시교육청',
    datePosted: '2026-12-22',
    url: 'https://edu.mmooaa.com/post/pen-job-1187165',
    sourceCode: 'pen_job',
    sourceId: 'pen-job-1187165',
    title: '2026학년도 동성초등학교(사립) 교육공무직원(조리실무사) 채용',
    headline: GUIDE_165.headline,
    body: BODY_165_LIVE,
    description:
      '학교법인 인산학원 동성초등학교가 2026학년도 교육공무직원 조리실무사 1명을 채용합니다. 계약은 채용일부터 정년퇴직일까지(수습 3개월)이고 월 기본급 2,144,500원·급식비 160,000원·위험수당 70,000원이며 2027.1.6.',
    validThrough: '2027-01-06',
    amount: GUIDE_165.quick.amount,
    target: GUIDE_165.quick.who,
  },
  TODAY,
);
assert.equal(ld165Live.employmentType, 'TEMPORARY', 'guide 없이(수정 전)는 본문의 교육공무직원에 걸려 TEMPORARY');
const ld165Fixed = J.jobPostingJsonLd(
  {
    region: '부산',
    organization: '부산광역시교육청',
    datePosted: '2026-12-22',
    url: 'https://edu.mmooaa.com/post/pen-job-1187165',
    sourceCode: 'pen_job',
    sourceId: 'pen-job-1187165',
    title: '2026학년도 동성초등학교(사립) 교육공무직원(조리실무사) 채용',
    headline: GUIDE_165.headline,
    body: BODY_165_LIVE,
    description:
      '학교법인 인산학원 동성초등학교가 2026학년도 교육공무직원 조리실무사 1명을 채용합니다. 계약은 채용일부터 정년퇴직일까지(수습 3개월)이고 월 기본급 2,144,500원·급식비 160,000원·위험수당 70,000원이며 2027.1.6.',
    validThrough: '2027-01-06',
    amount: GUIDE_165.quick.amount,
    target: GUIDE_165.quick.who,
    guide: GUIDE_165,
  },
  TODAY,
);
assert.equal(ld165Fixed.employmentType, 'FULL_TIME', '1187165 — guide 를 함께 보면 FULL_TIME');
assert.equal(ld165Fixed.hiringOrganization.name, '동성초등학교');
assert.equal(ld165Fixed.baseSalary.value.value, 2144500);

const ld166Live = J.jobPostingJsonLd(
  {
    region: '부산',
    organization: '부산광역시교육청',
    datePosted: '2026-12-22',
    url: 'https://edu.mmooaa.com/post/pen-job-1187166',
    sourceCode: 'pen_job',
    sourceId: 'pen-job-1187166',
    title: '부산광역시립시민도서관 2027년도 고문헌실 운영 전문인력(일본어 전문가) 채용 변경공고(긴급)',
    headline: GUIDE_166.headline,
    body: BODY_166_LIVE,
    description:
      '부산광역시립시민도서관이 2027년 고문헌실 운영 전문인력(일본어 전문가) 1명을 긴급 채용합니다. 계약 2027.1.1.~12.31., 월 기본급 2,144,500원·급식비 160,000원에 명절휴가비·정기상여금을 더하며 12.28.',
    validThrough: '2026-12-28',
    amount: GUIDE_166.quick.amount,
    target: GUIDE_166.quick.who,
  },
  TODAY,
);
assert.equal('employmentType' in ld166Live, false, 'guide 없이(수정 전)는 고용형태가 빠졌다');
const ld166Fixed = J.jobPostingJsonLd(
  {
    region: '부산',
    organization: '부산광역시교육청',
    datePosted: '2026-12-22',
    url: 'https://edu.mmooaa.com/post/pen-job-1187166',
    sourceCode: 'pen_job',
    sourceId: 'pen-job-1187166',
    title: '부산광역시립시민도서관 2027년도 고문헌실 운영 전문인력(일본어 전문가) 채용 변경공고(긴급)',
    headline: GUIDE_166.headline,
    body: BODY_166_LIVE,
    description:
      '부산광역시립시민도서관이 2027년 고문헌실 운영 전문인력(일본어 전문가) 1명을 긴급 채용합니다. 계약 2027.1.1.~12.31., 월 기본급 2,144,500원·급식비 160,000원에 명절휴가비·정기상여금을 더하며 12.28.',
    validThrough: '2026-12-28',
    amount: GUIDE_166.quick.amount,
    target: GUIDE_166.quick.who,
    guide: GUIDE_166,
  },
  TODAY,
);
assert.equal(ld166Fixed.employmentType, 'TEMPORARY', '1187166 — guide 를 함께 보면 TEMPORARY');
assert.equal(ld166Fixed.hiringOrganization.name, '부산광역시립시민도서관');
assert.equal(ld166Fixed.workHours, '주40시간, 1일 8시간');

// guide 가 없고 본문에만 근거가 있는 기존 동작도 유지된다
assert.equal(
  J.jobPostingJsonLd(
    { ...base, title: title165, body: body165, validThrough: '2027-01-06', amount: '급식비 160,000원 + 위험수당 70,000원', target: '위생분야 건강진단 적격자인 자' },
    TODAY,
  ).employmentType,
  'FULL_TIME',
);
assert.equal(
  J.jobPostingJsonLd(
    { ...base, title: title166, body: body166, validThrough: '2026-12-28', amount: '명절휴가비 설·추석 각 1,072,250원' },
    TODAY,
  ).employmentType,
  'TEMPORARY',
);

console.log('1223-job-posting: ok');
