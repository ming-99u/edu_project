// 2026-12-25 점검 — 1187416 평생학습프로그램 강사 employmentType · 자료형(doc_type) 체크리스트 문구
//   node tests/1225-edu.test.cjs
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { lib } = require("./_load-ts.cjs");

const J = lib("job-posting");
const read = (rel) => fs.readFileSync(path.join(__dirname, "..", rel), "utf8");

// ── 1) pen_job:1187416 — 평생학습프로그램 강사 36명 → PART_TIME ──────────────
const headline1187416 = "시민도서관 2027 평생학습프로그램 강사 36명 — 강사료 회당 2시간 18만원, 1.6. 17:00 마감";
const target1187416 =
  "해당 분야 전공자, 자격증 소지자, 강의 경력자 중 하나 이상을 갖춘 자 — 유아·어린이 주중·주말·성인 주간·야간·노인·학교지원 7개 영역";
const amount1187416 =
  "강사료 회당 2시간 180,000원(기본 1시간 120,000원, 초과 1시간 60,000원) · 7개 영역 36명, 72개 프로그램";

assert.equal(J.employmentTypeOf(headline1187416, target1187416, amount1187416), "PART_TIME");
assert.equal(J.employmentTypeOf("2027년 시민도서관 평생학습프로그램 강사 모집"), "PART_TIME");

const ld1187416 = J.jobPostingJsonLd(
  {
    region: "부산",
    organization: "부산광역시교육청",
    datePosted: "2026-12-24",
    url: "https://edu.mmooaa.com/post/pen-job-1187416",
    sourceCode: "pen_job",
    sourceId: "pen-job-1187416",
    title: "2027년 시민도서관 평생학습프로그램 공개모집",
    headline: headline1187416,
    validThrough: "2027-01-06",
    amount: amount1187416,
    target: target1187416,
  },
  "2026-12-25",
);
assert.ok(ld1187416, "1187416 JobPosting 이 나온다");
assert.equal(ld1187416.employmentType, "PART_TIME", "employmentType 이 비어 있지 않다");

// 강사 fallback 은 다른 고용형태 낱말이 어디에도 없을 때만 — 기간제·정규직 강사는 앞 규칙이 먼저 잡는다
assert.equal(J.employmentTypeOf("기간제 강사 채용"), "TEMPORARY");
assert.equal(J.employmentTypeOf("정규직 강사 채용"), "FULL_TIME");
assert.equal(J.instructorTypeOf("프로그램 운영 강사 모집"), "PART_TIME");
assert.equal(J.instructorTypeOf("강사료 회당 2시간 180,000원"), null, "강사료는 강사가 아니다");
assert.equal(J.instructorTypeOf("해당 분야 전공자"), null);

// 기존 판정은 그대로 — 1187431 은 계약제교원(TEMPORARY), 1187432 는 개인위탁(PART_TIME)
assert.equal(J.employmentTypeOf("2027학년도 부산예술중학교 2차 계약제교원 선발 공고(예술교과-미술) 재공고", "전공과목 4년제 대학·대학원 졸업자", "급여 없음"), "TEMPORARY");
assert.equal(J.employmentTypeOf("2027학년도 부산예술중학교 자유학기제 프로그램 개인위탁 운영자(강사) 채용 재공고", "중창 분야 자격증 소지자", ""), "PART_TIME");

// ── 2) 자료형(doc_type) 체크리스트 문구 — "신청" 기준 문구를 쓰지 않는다 ──────
const sections = read("components/ProgramGuideSections.tsx");
assert.match(sections, /guide\.docType === "material" \|\| guide\.docType === "form"/, "docType 분기");
assert.ok(sections.includes("적용 대상인지 확인해 보세요"), "자료형 체크리스트 제목");
assert.ok(sections.includes("이 기준에 해당하는지 확인해 보세요. 실제 적용은 담당 기관 안내를 따르세요."), "자료형 체크리스트 하단 문구");
assert.ok(sections.includes("신청해 볼 만해요. 최종 자격은 담당 기관 심사로 정해져요."), "공고형 문구는 그대로 남는다");
assert.ok(sections.includes("나도 받을 수 있을까? 체크해 보세요"), "공고형 체크리스트 제목 유지");

// 상단 버튼 문구 — 자료형·서식형은 '신청 방법 보기'가 아니라 원문·기준으로 간다
const postPage = read("app/post/[slug]/page.tsx");
assert.match(postPage, /const applyLabel = docType === "material" \|\| docType === "form" \? "원문·기준 보기 ↓" : "신청 방법 보기 ↓"/);
assert.equal((postPage.match(/label=\{applyLabel\}/g) || []).length, 2, "상단·옆 칸 버튼 모두 applyLabel");

console.log("1225-edu: ok");
