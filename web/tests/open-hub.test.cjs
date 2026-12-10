// 마감·보관 통일: 목록·검색·사이트맵이 status='expired' 와 "종료일이 지난 자료"를 둘 다 거르는지
const test = require("node:test");
const assert = require("node:assert/strict");
const { lib } = require("./_load-ts.cjs");

const deadline = lib("deadline");
const openHub = lib("open-hub");

const NOW = new Date("2026-12-03T03:00:00Z"); // KST 2026-12-03 12:00

test("kstToday — 러너가 UTC 여도 한국 날짜", () => {
  assert.equal(deadline.kstToday(NOW), "2026-12-03");
  assert.equal(deadline.kstToday(new Date("2026-12-03T22:30:00Z")), "2026-12-04");
});

test("isPastEnd — 종료일이 오늘보다 앞서면 지난 것, 오늘·상시는 아님", () => {
  assert.equal(deadline.isPastEnd("2026-12-02", null, NOW), true);
  assert.equal(deadline.isPastEnd("2026-12-03", null, NOW), false);
  assert.equal(deadline.isPastEnd(null, "상시", NOW), false);
  assert.equal(deadline.isPastEnd(null, null, NOW), false);
  assert.equal(deadline.isPastEnd(null, "2026-11-02 ~ 2026-11-20", NOW), true);
  assert.equal(deadline.isPastEnd(null, "2026-11-02 ~ 2026-12-20", NOW), false);
});

test("openEndFilter — 종료일 없는 자료는 남기고 지난 자료만 DB 에서 뺀다 (apply_end)", () => {
  assert.equal(deadline.openEndFilter("2026-12-03"), "apply_end.is.null,apply_end.gte.2026-12-03");
});

test("buildOpenHub — 마감된 자료는 빠지고 묶음·건수가 맞는다", () => {
  const rows = [
    { slug: "a", name: "연가 사용 안내", category: "복무·휴가", region: "서울", apply_end: "2026-12-05" },
    { slug: "b", name: "맞춤형복지 점수", category: "맞춤형복지", region: "경기", apply_end: "2026-12-10" },
    { slug: "c", name: "전국 공통 연수", category: "연수·자격", region: "전국", apply_end: null, deadline: "상시" },
    { slug: "closed", name: "지난 자료", region: "서울", apply_end: "2026-12-01" },
    { slug: null, name: "슬러그 없음", region: "서울", apply_end: "2026-12-30" },
  ];
  const hub = openHub.buildOpenHub(rows, NOW);
  assert.equal(hub.total, 3);
  assert.deepEqual(hub.closingSoon.map((i) => i.slug), ["a", "b"]);
  assert.equal(hub.todayCount, 0);
  assert.equal(hub.withinWeek, 2);
  assert.equal(hub.later, 0);
  assert.equal(hub.always, 1);
  assert.equal(hub.unknown, 0);
  assert.deepEqual(hub.regions, [
    { name: "경기", count: 1 },
    { name: "서울", count: 1 },
    { name: "전국", count: 1 },
  ]);
  assert.equal(hub.all[hub.all.length - 1].slug, "c"); // 상시는 뒤
  assert.equal(hub.all[0].dday, "D-2");
});

test("buildOpenHub — 묶음이 겹치지 않아 합계가 총계와 맞는다 (2026-12-10 /open 53 vs 54)", () => {
  const rows = [
    { slug: "today1", name: "오늘 마감 1", apply_end: "2026-12-03" },
    { slug: "today2", name: "오늘 마감 2", deadline: "2026-12-03" },
    { slug: "d1", name: "내일 마감", apply_end: "2026-12-04" },
    { slug: "d7", name: "7일 뒤", apply_end: "2026-12-10" },
    { slug: "d12", name: "8일 이후", apply_end: "2026-12-15" },
    { slug: "always", name: "상시 모집", deadline: "상시" },
    { slug: "unknown", name: "기간 확인", deadline: null, apply_end: null },
  ];
  const hub = openHub.buildOpenHub(rows, NOW);
  assert.equal(hub.total, 7);
  assert.equal(hub.todayCount, 2);
  assert.equal(hub.withinWeek, 2, "오늘 마감은 7일 안에 다시 세지 않는다");
  assert.equal(hub.later, 1);
  assert.equal(hub.always, 1);
  assert.equal(hub.unknown, 1);
  assert.equal(hub.todayCount + hub.withinWeek + hub.later + hub.always + hub.unknown, hub.total);
  // 배지 — 날짜를 못 읽은 글은 '상시'가 아니라 '기간 확인'
  const badge = Object.fromEntries(hub.all.map((i) => [i.slug, i.dday]));
  assert.equal(badge.always, "상시");
  assert.equal(badge.unknown, "기간 확인");
  assert.equal(badge.today1, "오늘 마감");
});

test("targetBucketOf — 제목·대상에서 교직원 대상 묶음 하나", () => {
  assert.equal(openHub.targetBucketOf({ name: "신규 교사 임용 안내" }), "교사"); // 앞 묶음이 이긴다
  assert.equal(openHub.targetBucketOf({ name: "교감·교장 연수" }), "관리자(교장·교감)");
  assert.equal(openHub.targetBucketOf({ name: "2026년 안내", target: "교육공무직" }), "교육공무직·기간제");
  assert.equal(openHub.targetBucketOf({ name: "아무 자료" }), null);
});
