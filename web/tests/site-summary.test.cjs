// lib/site.ts cleanSummary — 카드 리드에서 제목 되풀이·공문 상투어 걷어 내기 (node tests/site-summary.test.cjs)
//
// 2026-12-12 점검
//  1) /latest 카드 리드 = "2027학년도 대명여자고등학교 … 채용 공고 ※ 기타 자세한 사항은 공고문을 참조바랍니다."
//     — 제목을 한 번 더 쓰고 '공고문 참조'만 붙어 카드가 정보를 주지 못했다(리드가 원문 그대로인 글 23%).
//  2) 같은 제목이 두 번 + "1부." 로 끝나는 글도 있었다.
//  3) 있는 정보는 지우지 않는다 — 제목과 겹치지 않는 짧은 요약("지침")은 그대로 둔다.
const assert = require('node:assert/strict');
const { lib } = require('./_load-ts.cjs');

const S = lib('site');

assert.equal(
  S.cleanSummary(
    '2027학년도 대명여자고등학교 기간제교사 및 시간강사 채용 공고 ※ 기타 자세한 사항은 공고문을 참조바랍니다.',
    '2027학년도 대명여자고등학교 기간제교사 및 시간강사 채용',
  ),
  '',
  '제목 + 공고문 참조만 남으면 요약을 비운다',
);

assert.equal(
  S.cleanSummary(
    '2027학년도 남성여자고등학교 기간제교사 채용 공고 2027학년도 남성여자고등학교 기간제교사 채용 공고1부.',
    '2027학년도 남성여자고등학교 기간제교사 채용',
  ),
  '',
  '같은 제목이 두 번 + 첨부 수 표기',
);

assert.equal(S.cleanSummary('지침', '2026년도 공무원 주택임차비 지원 계획'), '지침', '짧아도 정보가 있으면 남긴다');
assert.equal(
  S.cleanSummary('기간제·공무직 자료', '공공부문 비정규직 처우개선 가이드라인'),
  '기간제·공무직 자료',
  '제목과 겹치지 않는 요약은 그대로',
);

const real =
  '부산한별학교가 겨울방학 방과후학교 외부강사 7명을 모집한다. 서류는 12월 17일 12시 도착분까지 낸다.';
assert.equal(
  S.cleanSummary(real, '2026학년도 부산한별학교 겨울방학 중 방과후학교 개인위탁 외부강사 모집'),
  real,
  '정보가 있는 문장은 건드리지 않는다',
);

// 문장 끝 상투어만 걷어 내고 앞 문장은 살린다
assert.equal(
  S.cleanSummary('접수는 12월 17일 13시까지입니다. ※ 자세한 사항은 붙임 참조', '접수 안내'),
  '접수는 12월 17일 13시까지입니다.',
);

assert.equal(S.cleanSummary(null, '아무 제목'), '');
assert.equal(S.cleanSummary('', ''), '');

console.log('site-summary: ok');
