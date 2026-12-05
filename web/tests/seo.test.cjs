// lib/seo.ts — title·description 규칙 확인 (node tests/seo.test.cjs)
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

function load(file) {
  const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib', file), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;
  const mod = { exports: {} };
  const req = (id) => (id.startsWith('./') ? load(id.slice(2) + '.ts') : require(id));
  new Function('exports', 'require', 'module', code)(mod.exports, req, mod);
  return mod.exports;
}
const seo = load('seo.ts');
const endsSentence = (s) => /[.?!]$/.test(s);

// 조사
assert.equal(seo.josa('복지점수', '은', '는'), '복지점수는');
assert.equal(seo.josa('맞춤형복지', '은', '는'), '맞춤형복지는');
assert.equal(seo.josa('K-Startup', '은', '는'), 'K-Startup은(는)');

// title — 교직원 자료 꼬리말 (글 유형마다 다르다)
// 자료형(지침·운영계획·매뉴얼)은 "언제까지 신청"하는 글이 아니다 — 개정 내용·적용 기준
assert.equal(seo.programTitle('2026년 공무원 맞춤형복지제도 운영계획', '2026-03-31'), '2026년 공무원 맞춤형복지제도 운영계획 개정 내용·적용 기준');
assert.equal(seo.programTitle('맞춤형복지 시스템 매뉴얼', '2026-03-10', '프로그램/서비스(서비스) / 년'), '맞춤형복지 시스템 매뉴얼 개정 내용·적용 기준 (2026)');
// 공고형은 예전과 같다 — 현금성 지원 내용 / 서비스는 준비서류
assert.equal(seo.programTitle('2026년 나눔 장학금 모집 공고', '2026-03-31'), '2026년 나눔 장학금 모집 공고 대상·기간·지원내용');
assert.equal(
  seo.programTitle('2026년 방과후 돌봄 프로그램 참여 신청', '2026-03-31', '프로그램/서비스(서비스) / 년'),
  '2026년 방과후 돌봄 프로그램 참여 신청 대상·기간·준비서류',
);
// 서식형
assert.equal(seo.programTitle('2026년 신청서 서식', '2026-03-31'), '2026년 신청서 서식 서식·작성요령');
// 가공 결과(guide.doc_type)가 있으면 제목보다 그것을 믿는다
assert.equal(
  seo.programTitle('2026년 안내', '2026-03-31', '', 'material'),
  '2026년 안내 개정 내용·적용 기준',
);
assert.equal(seo.isCashBenefit(''), true, '유형을 모르면 기존 제목 유지');

// description — 원문 필드가 지저분한 자료
const raw = seo.programDescription({
  name: '2026년 공무원 맞춤형복지제도 운영계획', category: '맞춤형복지', region: '충북',
  amount: '기본복지점수 1,000점 일률 배정\n* 근속 1년당 10점', deadline: '2026-12-15',
});
assert.ok(endsSentence(raw), raw);
assert.ok(raw.length >= seo.DESC_MIN && raw.length <= seo.DESC_MAX, `${raw.length}: ${raw}`);
assert.match(raw, /충북교육청의 맞춤형복지 자료이에요/);
assert.ok(!raw.includes('*'));

// 요약이 있으면 그 문장으로 시작한다
const refined = seo.programDescription({
  name: '2026년 교육공무직원 맞춤형복지제도 운영계획', summary: '교육공무직원의 복지점수와 단체보험 기준을 정한 운영계획이에요.',
  category: '기간제·공무직', region: '충북', deadline: '2026-01-01 ~ 2026-12-31',
});
assert.ok(endsSentence(refined) && refined.length <= seo.DESC_MAX, refined);
assert.match(refined, /^교육공무직원의 복지점수와/);
assert.match(refined, /2026-01-01부터 2026-12-31까지예요/);

// 아주 긴 요약 문장은 건너뛰고 템플릿으로 채운다 (자르지 않는다)
const long = seo.programDescription({ name: '긴 자료', summary: '가'.repeat(200) + '요.', category: '복무·휴가' });
assert.ok(!long.includes('가가가') && endsSentence(long), long);

// 고정 문구 맞추기
const fit = seo.fitDescription('첫 문장이에요. ' + '두 번째 문장은 꽤 길어요 '.repeat(12) + '끝이에요.');
assert.equal(fit, '첫 문장이에요.');

// 2차 가공된 금액(이미 문장)에는 "이에요"를 붙이지 않는다
const sent = seo.programDescription({
  name: '2026년 맞춤형복지 단체보험 청구 안내', summary: '단체보험 청구 방법과 서식을 안내한 자료예요.',
  category: '맞춤형복지', region: '부산', amount: '청구 마감은 매년 12월 15일까지예요.', deadline: '2026-12-15',
});
assert.ok(!/요예요|요이에요/.test(sent), sent);

// 시·도로 알아볼 수 없는 지역 값은 쓰지 않는다
const bad = seo.programDescription({ name: '이상한 자료', category: '제휴·생활', region: '2026년', deadline: '상시' });
assert.ok(!bad.includes('2026년교육청의'), bad);

// 허브 title/description — 숫자가 들어가고 완결 문장, 길이 제한
assert.equal(seo.hubTitle('경기', 17, 2026), '경기 교직원 복지 자료 2026 — 17건');
assert.equal(seo.hubTitle('맞춤형복지', 0, 2026), '맞춤형복지 교직원 복지 자료 2026');
const hd = seo.hubDescription({ name: '경기', count: 17, byCategory: { 맞춤형복지: 12, "복무·휴가": 3, "수당·급여": 2 } });
assert.ok(hd.length >= seo.DESC_MIN && hd.length <= seo.DESC_MAX && endsSentence(hd), hd);
assert.match(hd, /17건.*맞춤형복지 12건·복무·휴가 3건·수당·급여 2건/);
const hd0 = seo.hubDescription({ name: '맞춤형복지', count: 0, intro: '복지점수와 단체보험 기준을 모았어요.' });
assert.ok(hd0.startsWith('복지점수와') && hd0.length <= seo.DESC_MAX, hd0);

console.log('SEO title/description checks passed');
