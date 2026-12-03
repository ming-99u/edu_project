// lib/recommend.ts — 네 사이트 공통 "비슷한 공고" 점수식 (2026-12-03 사용자 승인 기준)
const test = require("node:test");
const assert = require("node:assert/strict");
const { lib } = require("./_load-ts.cjs");

const recommend = lib("recommend");

// 기준일은 고정 — 오늘(한국 시간)에서 3일 뒤 마감 등으로 계산한다
const NOW = new Date("2026-12-03T03:00:00Z"); // KST 2026-12-03 12:00

function cand(over = {}) {
  return {
    slug: "a",
    name: "청년 월세 지원",
    summary: "청년 1인 가구 월세",
    category: "주거",
    region: "서울",
    district: "관악구",
    applicationEnd: "2026-12-20",
    views: 0,
    createdAt: "2026-11-01",
    ...over,
  };
}

test("지역: 같은 시·도 +3, 전국 공통 +1, 다른 지역 0", () => {
  const seed = { region: "서울", category: null, keywords: [] };
  assert.equal(recommend.recommendScore(seed, cand(), NOW), 3);
  assert.equal(recommend.recommendScore(seed, cand({ region: "전국" }), NOW), 1);
  assert.equal(recommend.recommendScore(seed, cand({ region: "부산" }), NOW), 0);
});

test("분야: 같으면 +2", () => {
  const seed = { category: "주거" };
  assert.equal(recommend.recommendScore(seed, cand({ region: "부산" }), NOW), 2);
  assert.equal(recommend.recommendScore({ category: "청년" }, cand({ region: "부산" }), NOW), 0);
});

test("키워드: 겹치는 낱말마다 +2", () => {
  const seed = { keywords: ["청년", "월세"] };
  // 이름·요약에 둘 다 있다 → +4
  assert.equal(recommend.recommendScore(seed, cand({ region: "부산" }), NOW), 4);
  const one = cand({ region: "부산", name: "청년 적금", summary: "청년 대상" });
  assert.equal(recommend.recommendScore(seed, one, NOW), 2);
});

test("마감 임박: 7일 이내 +1, 지났거나 멀면 0", () => {
  const seed = {};
  assert.equal(recommend.recommendScore(seed, cand({ region: "부산", applicationEnd: "2026-12-10" }), NOW), 1); // D-7
  assert.equal(recommend.recommendScore(seed, cand({ region: "부산", applicationEnd: "2026-12-11" }), NOW), 0); // D-8
  assert.equal(recommend.recommendScore(seed, cand({ region: "부산", applicationEnd: "2026-12-03" }), NOW), 1); // 오늘
});

test("합산: 지역3 + 분야2 + 키워드4 + 임박1", () => {
  const seed = { region: "서울", category: "주거", keywords: ["청년", "월세"] };
  assert.equal(recommend.recommendScore(seed, cand({ applicationEnd: "2026-12-05" }), NOW), 10);
});

test("동점: 마감 임박 → 인기(views) → 최신", () => {
  const seed = { region: "부산" }; // 지역 점수를 모두 0 으로
  const rows = [
    cand({ slug: "late", applicationEnd: "2026-12-30", views: 99, createdAt: "2026-12-01" }),
    cand({ slug: "soon", applicationEnd: "2026-12-12", views: 1, createdAt: "2026-11-01" }),
    cand({ slug: "popular", applicationEnd: "2026-12-30", views: 500, createdAt: "2026-11-02" }),
    cand({ slug: "new", applicationEnd: "2026-12-30", views: 0, createdAt: "2026-11-30" }),
  ];
  const ranked = recommend.rankRecommendations(rows, seed, 4, NOW).map((r) => r.slug);
  assert.deepEqual(ranked, ["soon", "popular", "late", "new"]);
});

test("상시(종료일 없음)는 마감 있는 글 뒤로", () => {
  const rows = [
    cand({ slug: "always", applicationEnd: null, deadlineText: "상시" }),
    cand({ slug: "dated", applicationEnd: "2026-12-31" }),
  ];
  const ranked = recommend.rankRecommendations(rows, {}, 2, NOW).map((r) => r.slug);
  assert.deepEqual(ranked, ["dated", "always"]);
});

test("마감 지난 글은 후보에서 빼고, 제외 목록도 지킨다", () => {
  const rows = [
    cand({ slug: "closed", applicationEnd: "2026-12-01" }),
    cand({ slug: "closed-by-text", applicationEnd: null, deadlineText: "2026-11-02 ~ 2026-11-20" }),
    cand({ slug: "me" }),
    cand({ slug: "open" }),
  ];
  const ranked = recommend.rankRecommendations(rows, { excludeSlugs: ["me"] }, 5, NOW).map((r) => r.slug);
  assert.deepEqual(ranked, ["open"]);
});

test("모자라면 limit 까지 채운다 (최소 보장은 호출부가 후보를 넉넉히 넘긴다)", () => {
  const rows = [cand({ slug: "1" }), cand({ slug: "2" }), cand({ slug: "3" })];
  assert.equal(recommend.rankRecommendations(rows, {}, 3, NOW).length, 3);
  assert.equal(recommend.rankRecommendations(rows, {}, 5, NOW).length, 3);
});

test("keywordsOf — 흔한 낱말·숫자·한 글자는 뺀다", () => {
  const words = recommend.keywordsOf("2026년 청년 월세 지원사업 신청 안내", ["청년", "관악구"]);
  assert.ok(words.includes("청년"));
  assert.ok(words.includes("월세"));
  assert.ok(words.includes("관악구"));
  assert.ok(!words.includes("지원사업"));
  assert.ok(!words.includes("2026년"));
  assert.equal(new Set(words).size, words.length); // 중복 없음
});

test("점수 가중치는 한 곳에서만 정한다", () => {
  assert.deepEqual(recommend.RECOMMEND_WEIGHTS, {
    region: 3,
    nationwide: 1,
    category: 2,
    keyword: 2,
    closingSoon: 1,
  });
  assert.equal(recommend.RECOMMEND_MIN, 3);
});
