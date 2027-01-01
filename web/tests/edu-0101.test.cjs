// 2027-01-01 점검 — 교원모아 웹 수정 1건 (node tests/edu-0101.test.cjs)
//
// 연도 경계 하이드레이션 오류(#418) — /latest·/timeline·/category/contract
//   deadlineDisplay() 가 `endYear !== now.getFullYear()` 로 연도를 붙이는데,
//   서버(UTC 러너·캐시)가 2026-12-31 22:00 UTC(= 2027-01-01 07:00 KST)에 렌더하면 서버는 "2027년"을 붙이고
//   브라우저(KST 2027)는 빼서 SSR↔클라 텍스트가 갈렸다("2027년 1월 11일까지" ↔ "1월 11일까지").
//   → '올해'를 kstToday(now) 의 해로 판정해 서버·클라이언트·해외 이용자가 같은 연도를 본다.
const assert = require("node:assert/strict");
const { lib } = require("./_load-ts.cjs");

const deadline = lib("deadline");

// 같은 순간 — UTC 로는 아직 2026년, KST 로는 이미 2027년
const SERVER_NOW = new Date("2026-12-31T22:00:00Z");
const CLIENT_NOW = new Date("2027-01-01T07:00:00+09:00");
assert.equal(SERVER_NOW.getTime(), CLIENT_NOW.getTime());
assert.equal(SERVER_NOW.getUTCFullYear(), 2026);
assert.equal(new Date(CLIENT_NOW.getTime() + 9 * 3600e3).getUTCFullYear(), 2027);

// ① 서버(UTC)와 클라이언트(KST)가 같은 문장을 만든다 — 2027년 1월 마감
{
  const server = deadline.deadlineDisplay(null, "2027-01-11", SERVER_NOW);
  const client = deadline.deadlineDisplay(null, "2027-01-11", CLIENT_NOW);
  // 고치기 전에는 서버(UTC 2026)만 "2027년 1월 11일까지" 를 만들고 클라는 "1월 11일까지" 였다
  assert.equal(server.text, "1월 11일까지");
  assert.equal(client.text, "1월 11일까지");
  assert.equal(server.text, client.text, "서버·클라 하이드레이션 문장이 같아야 한다");
  assert.equal(server.dday, client.dday);
  assert.equal(server.dday, "D-10");
}

// ② 기간 문구(시작 ~ 끝) 도 같다 — /category/contract 에서 갈리던 문형
{
  const text = "2027-01-02 ~ 2027-01-13";
  const server = deadline.deadlineDisplay(text, "2027-01-13", SERVER_NOW);
  const client = deadline.deadlineDisplay(text, "2027-01-13", CLIENT_NOW);
  assert.equal(server.text, "1월 2일 ~ 1월 13일");
  assert.equal(client.text, "1월 2일 ~ 1월 13일");
}

// ③ 연도 경계가 아니면 예전처럼 올해는 연도를 붙이지 않는다
{
  const now = new Date("2026-12-03T03:00:00Z"); // KST 2026-12-03 12:00
  assert.equal(deadline.deadlineDisplay(null, "2026-12-10", now).text, "12월 10일까지");
  assert.equal(deadline.deadlineDisplay(null, "2027-02-28", now).text, "2027년 2월 28일까지");
  // 연말(아직 KST 2026)에는 내년 마감이면 해를 붙인다 — 2027년이 된 클라도 같은 KST 기준이다
  const eve = new Date("2026-12-31T03:00:00Z"); // KST 2026-12-31 12:00
  assert.equal(deadline.deadlineDisplay(null, "2027-01-11", eve).text, "2027년 1월 11일까지");
}

// 2027년 새벽(UTC 12-31)에도 해를 KST '올해'(2027)와 비교한다 — 지난해 마감은 해를 붙이고 마감 처리
{
  const server = deadline.deadlineDisplay(null, "2026-12-31", SERVER_NOW);
  assert.equal(server.text, "2026년 12월 31일까지");
  assert.equal(server.dday, "마감됨");
  assert.equal(server.closed, true);
}
