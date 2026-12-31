// 2026-12-31 점검 — 교원모아 웹 수정 2건 (node tests/edu-1231.test.cjs)
//
// ① `/open?cat=<분야>` React 하이드레이션 오류(#418) — #79 회귀
//    middleware 가 `/open?cat=<분야>` 를 `/open/cat/<slug>` 로 rewrite 해서 서버 usePathname 은 `/open/cat/<slug>`,
//    브라우저 usePathname 은 `/open` 이다. lib/ad-policy.ts allowedSurfaces 가 `/open/cat/…` 를 NONE 으로 봐서
//    '공식 사이트 아님' 고지·광고 지면 판정이 SSR 과 클라이언트에서 달라졌다 → 목록 규칙에 `/open/` 포함.
// ② 자료형(지침·서식) '청구 마감' 웹 필터 예외 — 서울·충북·제주 맞춤형복지 지침 3건
//    DB 는 published 인데 웹 필터(isPastEnd · buildOpenHub days<0)가 deadline(청구 마감)을 신청 종료일로 보고
//    목록·사이트맵·API·통계·llms 에서 빼고 상세를 `(마감)`·noindex 로 남겼다 → 행 단위 isPastEndFor 로 통일하고
//    `/open` 의 '청구 마감 지난 자료'(claimDeadlineOf · pastClaim)가 받게 한다.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { lib } = require("./_load-ts.cjs");

const adPolicy = lib("ad-policy");
const deadline = lib("deadline");
const openHub = lib("open-hub");

const ROOT = path.resolve(__dirname, "..");
const read = (rel) => fs.readFileSync(path.join(ROOT, rel), "utf8");

const NOW = new Date("2026-12-31T03:00:00Z"); // KST 2026-12-31 12:00

// ── ① /open/cat/<분야> — 서버 rewrite 경로도 /open 과 같은 광고 지면 ──────
assert.deepEqual(adPolicy.allowedSurfaces("/open/cat/contract"), ["grid", "side"], "/open/cat/<분야> 는 목록이다");
assert.deepEqual(adPolicy.allowedSurfaces("/open/cat/welfare"), adPolicy.allowedSurfaces("/open"), "/open 과 같은 지면");
assert.equal(adPolicy.showsNotOfficialNotice("/open/cat/contract"), true, "SSR 에서도 고지가 나와야 #418 이 안 난다");
assert.equal(adPolicy.loadsAdSense("/open/cat/contract"), true, "광고를 켜면 이 화면도 정상 지면");
assert.deepEqual(adPolicy.allowedSurfaces("/open"), ["grid", "side"], "기존 /open 규칙은 그대로");
assert.deepEqual(adPolicy.allowedSurfaces("/opening"), [], "/open/ 접두어만 — /opening 같은 경로는 목록이 아니다");
assert.deepEqual(adPolicy.allowedSurfaces("/auth/open/cat/x"), [], "광고 없음 규칙이 먼저다");

// ── ② 자료형(지침·서식)의 청구 마감은 신청 마감이 아니다 ─────────────────
const MATERIALS = [
  {
    id: "cbe_welfare:1569968",
    slug: "cbe-welfare-1569968",
    name: "2026년 공무원 맞춤형복지제도 운영계획",
    category: "맞춤형복지",
    region: "충북",
    apply_end: null,
    deadline: "2026-12-15",
  },
  {
    id: "jje_hr:1465147",
    slug: "jje-hr-1465147",
    name: "2026년도 공무원 맞춤형 복지제도 운영계획",
    category: "맞춤형복지",
    region: "제주",
    apply_end: null,
    deadline: "2026-12-15",
  },
  {
    id: "sen_welfare:20260324135215163",
    slug: "sen-welfare-20260324135215163",
    name: "2026년 공무원 및 기간제교원 맞춤형복지 업무처리 지침",
    category: "기간제·공무직",
    region: "서울",
    apply_end: null,
    deadline: "2026-12-02",
  },
];

for (const row of MATERIALS) {
  assert.equal(deadline.isGuideRow(row), true, `자료형으로 판정 — ${row.id}`);
  assert.equal(deadline.isPastEndFor(row, NOW), false, `청구 마감이 지났어도 신청은 끝나지 않았다 — ${row.id}`);
  assert.equal(deadline.closingEndFor(row), null, `신청 종료일 없음 — ${row.id}`);
  // 상세 페이지의 마감(제목 '(마감)' · noindex)은 isExpired(status) || isPastEndFor(program) — published 면 false
  assert.equal(false || deadline.isPastEndFor(row, NOW), false, `(마감)·noindex 가 풀린다 — ${row.id}`);
}

// 같은 날짜라도 공고형은 예전처럼 '마감'
assert.equal(deadline.isPastEndFor({ name: "2027학년도 기간제교사 채용 공고", apply_end: null, deadline: "2026-12-15" }, NOW), true);
// 자료형이라도 신청 종료일(apply_end)이 지났으면 마감
assert.equal(deadline.isPastEndFor({ ...MATERIALS[0], apply_end: "2026-12-30" }, NOW), true);
// 미래 날짜면 지나지 않았다
assert.equal(deadline.isPastEndFor({ ...MATERIALS[0], deadline: "2027-01-15" }, NOW), false);
// guide.doc_type(원본 JSON)·docType(파싱본)을 제목보다 먼저 믿는다 — 제목에 자료형 낱말이 없어도
assert.equal(deadline.isGuideRow({ name: "2026년 지원 안내", guide: { doc_type: "material" } }), true);
assert.equal(deadline.isGuideRow({ name: "2026년 지원 안내", guide: { docType: "form" } }), true);
assert.equal(deadline.isGuideRow({ name: "2026년 지원사업 안내", guide: { doc_type: "notice" } }), false);

// 상세 페이지 — 마감 판정과 D-day 표시가 행 단위 기준을 쓴다
const page = read("app/post/[slug]/page.tsx");
assert.match(page, /마감: isExpired\(program\.status\) \|\| isPastEndFor\(program\)/, "상세 마감 판정이 행 단위");
assert.doesNotMatch(page, /isPastEnd\(program\.apply_end/, "옛 행 무시 판정이 남아 있으면 안 된다");
assert.match(page, /const title = data\.마감 \? `\(마감\) \$\{baseTitle\}` : baseTitle/, "(마감) 제목은 data.마감 으로만 붙는다");
assert.match(page, /\.\.\.\(data\.마감 && \{ robots: \{ index: false, follow: true \} \}\)/, "noindex 도 data.마감 으로만");
assert.match(page, /deadlineDisplay\(docType === "notice" \? post\.마감일 : null, post\.신청마감일\)/, "자료형의 청구 마감은 D-day·'마감됨' 으로 세지 않는다");

// /open — '청구 마감 지난 자료' 가 3건을 받는다. '지금 볼 수 있는' 목록(all)에는 넣지 않는다
const hub = openHub.buildOpenHub(MATERIALS, NOW);
assert.equal(hub.pastClaim.length, 3, "청구 마감 지난 자료 3건");
assert.deepEqual(hub.pastClaim.map((i) => i.slug).sort(), MATERIALS.map((m) => m.slug).sort());
for (const item of hub.pastClaim) assert.equal(item.dday, "마감 지남");
assert.equal(hub.all.length, 0, "'지금 볼 수 있는' 목록에 섞지 않는다");
assert.equal(hub.material, 0, "지침·자료 계산에서 빠진다");
assert.equal(hub.unknown, 0);
assert.equal(hub.total, 3, "전체 건수는 지난 청구 자료까지 센다");
const sum = hub.todayCount + hub.withinWeek + hub.later + hub.always + hub.unknown + hub.material + hub.pastClaim.length;
assert.equal(sum, hub.total, "묶음의 합이 총계와 맞는다");

// claimDeadlineOf — 자료형의 deadline 칸 날짜도 청구 마감으로 읽는다
assert.equal(openHub.claimDeadlineOf(MATERIALS[0]), "2026-12-15");
assert.equal(openHub.claimDeadlineOf(MATERIALS[2]), "2026-12-02");
assert.equal(openHub.claimDeadlineOf({ name: "2027학년도 기간제교사 채용 공고", deadline: "2026-12-15" }), null, "공고형 deadline 은 신청 마감이라 청구 마감이 아니다");

// 아직 오지 않은 청구 마감은 '기간 확인'이 아니라 지침·자료(D-day 를 세지 않는다)
const hubFuture = openHub.buildOpenHub([{ ...MATERIALS[0], slug: "future", deadline: "2027-01-15" }], NOW);
assert.equal(hubFuture.pastClaim.length, 0);
assert.equal(hubFuture.material, 1);
assert.equal(hubFuture.all[0].dday, "지침·자료");
assert.equal(hubFuture.later, 0, "청구 마감 날짜로 D-day 를 세지 않는다");

// 자료형이라도 신청 종료일(apply_end)이 있으면 공고처럼 D-day 를 센다
const hubApplied = openHub.buildOpenHub([{ ...MATERIALS[0], slug: "applied", apply_end: "2026-12-31" }], NOW);
assert.equal(hubApplied.todayCount, 1);
assert.equal(hubApplied.pastClaim.length, 0);
assert.equal(hubApplied.all[0].dday, "오늘 마감");

// ── db.ts — 목록·검색·추천·사이트맵·API·통계·llms 필터를 행 단위로 통일 ──
const db = read("lib/db.ts");
assert.doesNotMatch(db, /isPastEnd\(r\.apply_end, r\.deadline\)/, "옛 행 무시 필터가 남아 있으면 안 된다");
assert.ok((db.match(/isPastEndFor\(/g) || []).length >= 14, "목록·검색·추천·사이트맵·통계 필터 전부 행 단위");
assert.match(db, /\.select\("name,category,region,apply_end,deadline"\)/, "통계(fetchProgramStats)가 제목을 함께 읽는다");
assert.match(db, /\.select\("name,slug,collected_at,source_updated_at,created_at,deadline,apply_end"\)/, "사이트맵이 제목을 함께 읽는다");
assert.match(db, /\.select\("name,category,summary,guide,apply_end,deadline"\)/, "관리자 집계가 제목을 함께 읽는다");

// 카드·관련 자료·llms 도 자료형의 청구 마감을 신청 마감처럼 그리지 않는다
const card = read("components/ProgramCard.tsx");
assert.match(card, /const guideDoc = docKind\(f\.사업명\) !== "notice"/);
assert.match(card, /const deadline = guideDoc \|\| !f\.마감일 \?/);
const related = read("components/DetailRelated.tsx");
assert.match(related, /deadlineDisplay\(guideDoc \? null : rec\.fields\.마감일, null\)/);
const llms = read("app/llms.txt/route.ts");
assert.match(llms, /청구 마감\$\{daysUntil\(claim\) < 0 \? "\(지남\)" : ""\}/, "llms 는 자료형의 지난 청구 마감을 '청구 마감(지남)' 으로 적는다");

console.log("edu-1231: ok");
