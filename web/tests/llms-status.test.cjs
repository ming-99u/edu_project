// lib/llms-status.ts — llms.txt 머리말의 마지막 수집·제한 출처 한 줄 (2026-12-22)
//
// 라이브(12-22): 전북 jbe_budget 이 16일 연속 실패(RemoteDisconnected)인데 llms.txt 를 읽는
// 에이전트는 그 사실을 알 수 없었다. 수집 상태 행에서 KST 날짜·막힌 출처를 정확히 만든다.
const assert = require('node:assert/strict');
const { lib } = require('./_load-ts.cjs');

const S = lib('llms-status');

const rows = [
  { source: 'cbe_welfare', status: 'ok', last_attempt: '2026-12-21T22:10:00+00:00', last_success: '2026-12-21T22:10:00+00:00', consecutive_failures: 0 },
  { source: 'ice_labor', status: 'ok', last_attempt: '2026-12-21T22:11:00+00:00', last_success: '2026-12-21T22:11:00+00:00', consecutive_failures: 0 },
  { source: 'pen_job', status: 'warn', last_attempt: '2026-12-21T22:12:00+00:00', last_success: '2026-12-21T22:12:00+00:00', consecutive_failures: 0 },
  {
    source: 'jbe_budget',
    status: 'failed',
    last_attempt: '2026-12-21T22:09:00+00:00',
    last_success: null,
    consecutive_failures: 16,
    note: 'ApiError: 서버가 연결을 끊었습니다(RemoteDisconnected, 3회 시도)',
  },
];

assert.equal(S.kstDay('2026-12-21T22:09:00+00:00'), '2026-12-22', 'UTC 22시는 KST 다음 날이다');
assert.equal(S.kstDay('2026-12-22T03:00:00+00:00'), '2026-12-22');
assert.equal(S.kstDay(null), null);

const line = S.collectionStatusLine(rows);
assert.ok(line.includes('2026-12-22 KST 기준'), `마지막 수집일이 KST 날짜로 들어간다: ${line}`);
assert.ok(line.includes('출처 4곳 중 3곳 정상 수집'), `정상/전체 출처 수: ${line}`);
assert.ok(line.includes('전북특별자치도교육청 재무과 부서자료실(jbe_budget)'), `막힌 출처는 화면 이름으로: ${line}`);
assert.ok(line.includes('연속 16일 실패'), `연속 일수: ${line}`);
assert.ok(line.includes('성공 기록 없음'), `마지막 성공이 없으면 그렇게 적는다: ${line}`);
assert.ok(!line.includes('cbe_welfare'), '정상 출처는 나열하지 않는다');

// 모두 정상이면 '수집 제한' 문구가 없다
const allOk = S.collectionStatusLine(rows.slice(0, 3));
assert.ok(allOk.startsWith('수집 상태(2026-12-22 KST 기준): 출처 3곳 중 3곳 정상 수집.'), allOk);
assert.ok(!allOk.includes('수집 제한'), allOk);

// 마지막 성공일이 있는 막힌 출처(차단)
const blocked = S.collectionStatusLine([
  { source: 'ice_labor', status: 'blocked', last_attempt: '2026-12-19T23:00:00+00:00', last_success: '2026-12-18T22:00:00+00:00', consecutive_failures: 2 },
]);
assert.ok(blocked.includes('인천광역시교육청 노사협력과 자료실(ice_labor)'), blocked);
assert.ok(blocked.includes('연속 2일 실패, 마지막 성공 2026-12-19'), blocked);

// 표가 없거나 비면 줄 자체를 넣지 않는다
assert.equal(S.collectionStatusLine([]), null);
assert.equal(S.collectionStatusLine(null), null);

console.log('llms-status: ok');

// 홈·/open 한 줄 안내 (2027-01-02) — 막힌 출처가 있을 때만, 화면 이름으로
const limitedRows = [
  { source: 'cbe_welfare', status: 'ok', last_attempt: '2027-01-01T22:10:00+00:00', last_success: '2027-01-01T22:10:00+00:00', consecutive_failures: 0 },
  { source: 'ice_labor', status: 'blocked', last_attempt: '2027-01-01T22:10:00+00:00', last_success: '2026-12-31T22:10:00+00:00', consecutive_failures: 1 },
];
const notice = S.limitedSourcesNotice(limitedRows);
assert.ok(notice && notice.includes('인천광역시교육청 노사협력과 자료실'), `막힌 출처 이름: ${notice}`);
assert.ok(notice.includes('수집이 잠시 막혀'), notice);
assert.ok(!notice.includes('cbe_welfare'), '정상 출처는 넣지 않는다');
assert.equal(S.limitedSourcesNotice(limitedRows.slice(0, 1)), null, '모두 정상이면 줄이 없다');
assert.equal(S.limitedSourcesNotice([]), null);
assert.equal(S.limitedSourcesNotice(null), null);
console.log('llms-status limited notice: ok');
