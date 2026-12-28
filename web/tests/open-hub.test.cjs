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

// ── 2026-12-11: 상시 접수 감지 복구 · 지난 청구 마감 분리 ─────────────
test("isAlwaysOpen — 매월 정기 접수도 상시다 (전북 주택임차비)", () => {
  // 어제 '상시·수시·연중' 세 낱말만 보던 탓에 /open 상시가 0건이 됐다
  assert.equal(openHub.isAlwaysOpen({ name: "주택임차비", deadline: "상시 접수(매월 1~15일 신청)" }), true);
  assert.equal(openHub.isAlwaysOpen({ name: "주택임차비", deadline: "매월 1일 ~ 15일까지 신청" }), true);
  assert.equal(openHub.isAlwaysOpen({ name: "수시 채용", deadline: "수시 채용" }), true);
  assert.equal(openHub.isAlwaysOpen({ name: "연중 수시", deadline: "연중 수시" }), true);
  assert.equal(openHub.isAlwaysOpen({ name: "2026년 기준", deadline: "" }), false, "날짜를 못 읽은 글은 상시가 아니다");
  assert.equal(openHub.isAlwaysOpen({ name: "상시근로자 5인 미만", deadline: "상시근로자" }), false, "상시근로자는 상시 접수가 아니다");
});

test("buildOpenHub — 정기 접수는 상시로 세고, 청구 마감이 지난 자료는 따로 묶는다", () => {
  const rows = [
    { slug: "jbe", name: "2026년도 공무원 주택임차비 지원 계획", deadline: "상시 접수(매월 1~15일 신청)", region: "전북" },
    {
      slug: "sen",
      name: "2026년 공무원 맞춤형복지 업무처리 지침",
      region: "서울",
      summary: "2026년 서울특별시교육청 맞춤형복지 업무처리 지침이다. 자율항목 청구 마감은 2026년 12월 2일이며 단체보험은 생명·상해와 의료비 보장으로 구성된다.",
    },
    {
      slug: "future-claim",
      // 2026-12-28: 제목에 "안내"가 있으면 자료형으로 먼저 가므로(공고형 낱말 없음) 안내 없는 제목으로 둔다
      name: "2026년 경기 자율항목 복지점수 청구",
      region: "경기",
      summary: "자율항목 복지점수 청구 마감은 2026. 12. 15. 입니다.",
    },
  ];
  const hub = openHub.buildOpenHub(rows, NOW); // KST 2026-12-03
  assert.equal(hub.always, 1, "매월 정기 접수도 상시로 센다");
  assert.equal(hub.unknown, 1, "아직 오지 않은 청구 마감은 기간 확인");
  assert.equal(hub.pastClaim.length, 1, "지난 청구 마감은 따로");
  assert.equal(hub.pastClaim[0].slug, "sen");
  assert.equal(hub.pastClaim[0].dday, "마감 지남");
  assert.equal(hub.all.some((i) => i.slug === "sen"), false, "'지금 볼 수 있는' 목록에는 넣지 않는다");
  assert.equal(hub.total, 3, "전체 건수는 지난 청구 자료까지 센다");
  const sum = hub.todayCount + hub.withinWeek + hub.later + hub.always + hub.unknown + hub.pastClaim.length;
  assert.equal(sum, hub.total, "묶음의 합이 총계와 맞는다");
});

test("claimDeadlineOf — '청구 마감' 낱말 바로 뒤 연도 있는 날짜만 읽는다", () => {
  assert.equal(openHub.claimDeadlineOf({ name: "x", summary: "자율항목 청구 마감은 2026년 12월 2일이며" }), "2026-12-02");
  assert.equal(openHub.claimDeadlineOf({ name: "x", summary: "청구·영수증 승인 마감 2026. 12. 2." }), "2026-12-02");
  assert.equal(openHub.claimDeadlineOf({ name: "x", summary: "적용기간 2026. 1. 1.~12. 31." }), null, "적용기간은 청구 마감이 아니다");
  assert.equal(openHub.claimDeadlineOf({ name: "x", summary: "12월 2일까지 청구" }), null, "연도를 모르면 추정하지 않는다");
});

// ── 2026-12-12: '기간 확인' 쓰레기통 분리 ─────────────────────────
test("isMaterialDoc — 지침·매뉴얼·운영계획은 자료형이다", () => {
  assert.equal(openHub.isMaterialDoc({ name: "2026년 공무원 맞춤형복지제도 운영계획" }), true);
  assert.equal(openHub.isMaterialDoc({ name: "2026년 경기도교육청 교육공무직원 급여 업무 매뉴얼" }), true);
  assert.equal(openHub.isMaterialDoc({ name: "2025. 생활임금위원회 회의결과" }), true);
  assert.equal(openHub.isMaterialDoc({ name: "2027학년도 대명여자고등학교 기간제교사 및 시간강사 채용" }), false);
  assert.equal(openHub.isMaterialDoc({ name: "2027학년도 부산남중학교 자유학기제 프로그램 개인 위탁 운영자 모집" }), false);
});

test("buildOpenHub — 지침·자료는 '기간 확인'이 아니라 따로 센다 (라이브 34건)", () => {
  const rows = [
    // 지침·매뉴얼 — 신청 기간이 없는 게 정상
    { slug: "plan", name: "2026년 공무원 맞춤형복지제도 운영계획", region: "충북" },
    { slug: "manual", name: "2026년 경기도교육청 교육공무직원 급여 업무 매뉴얼", region: "경기" },
    // 날짜를 못 읽은 공고 — 원문을 확인해야 한다
    { slug: "notice", name: "2027학년도 대명여자고등학교 기간제교사 및 시간강사 채용", region: "부산" },
    // 마감 칸은 비었지만 요약에 '매월 1~15일 신청' — 상시 접수
    {
      slug: "jbe",
      name: "2026년도 공무원 주택임차비 지원 계획",
      region: "전북",
      summary: "전북특별자치도교육청이 주택임차비를 지원한다. 매월 1~15일 신청해 25일 선정, 말일경 송금한다.",
    },
  ];
  const hub = openHub.buildOpenHub(rows, NOW);
  assert.equal(hub.material, 2, "지침·매뉴얼은 자료형으로");
  assert.equal(hub.unknown, 1, "'기간 확인'에는 공고만 남는다");
  assert.equal(hub.always, 1, "요약의 '매월 1~15일 신청'도 상시로 센다");
  assert.equal(hub.total, 4);
  const sum = hub.todayCount + hub.withinWeek + hub.later + hub.always + hub.unknown + hub.material + hub.pastClaim.length;
  assert.equal(sum, hub.total, "묶음의 합이 총계와 맞는다");
  const badge = Object.fromEntries(hub.all.map((i) => [i.slug, i.dday]));
  assert.equal(badge.plan, "지침·자료");
  assert.equal(badge.notice, "기간 확인");
  assert.equal(badge.jbe, "상시");
  assert.deepEqual(hub.materialItems.map((i) => i.slug).sort(), ["manual", "plan"]);
});

test("isAlwaysOpen — 요약의 '매월 25일 지급'은 상시가 아니다", () => {
  assert.equal(
    openHub.isAlwaysOpen({ name: "급여 안내", deadline: null, apply_end: null, summary: "임금은 매월 17일에 지급한다." }),
    false,
  );
  assert.equal(
    openHub.isAlwaysOpen({ name: "주택임차비", deadline: null, apply_end: null, summary: "매월 1~15일 신청해 25일 선정" }),
    true,
  );
});
