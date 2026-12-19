// 2026-12-19 점검 — 기간·시간 표지가 있는 요약 제목에도 꼬리표를 붙이지 않는다.
//   jje_hr 1302089 "… 월 57시간 범위에서 …" · 1310108 "… 3개월 안에 써야" 는
//   날짜(12.22.)도 금액도 없어 HAS_OWN_PERIOD/AMOUNT 에 걸리지 않았고,
//   "개정 내용·적용 기준 (2026)" 이 붙어 <title> 이 70자를 넘었다.
const assert = require("node:assert/strict");
const ts = require("typescript");
const fs = require("node:fs");
const path = require("node:path");

function load(file) {
  const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, "../lib", file), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;
  const mod = { exports: {} };
  const req = (id) => (id.startsWith("./") ? load(id.slice(2) + ".ts") : require(id));
  new Function("exports", "require", "module", code)(mod.exports, req, mod);
  return mod.exports;
}

const seo = load("seo.ts");

const headlines = [
  "제주 지방공무원 시간외근무 연가 전환 — 월 57시간 범위에서 수당 대신 연가 적립",
  "제주 지방공무원 포상휴가 — 연 5일 이내, 부여일부터 3개월 안에 써야",
  "제주특별자치도교육감 소속 지방공무원 유연근무제 운영지침 — 출·퇴근 미지정 등 5일 → 유연근무 1개월 제한",
];
for (const headline of headlines) {
  const title = seo.programTitle(headline, "2026-12-18", "프로그램/서비스(서비스) / 년", "material");
  assert.equal(title, headline, `기간·시간 표지가 있으면 꼬리표 없이 headline 그대로: ${title}`);
  assert.ok(title.length <= 70, `제목이 70자 이하: ${title.length}자 — ${title}`);
}

// 날짜만 적힌 제목("3월 1일 ~ 3월 31일")도 기간 표지로 본다
assert.equal(
  seo.programTitle("2026년 상반기 연수 운영 3월 1일 ~ 3월 31일", "2026-03-01"),
  "2026년 상반기 연수 운영 3월 1일 ~ 3월 31일",
);

// 기간·금액 표지가 없는 제목은 예전처럼 꼬리표를 붙인다 (2026-12-18 규칙 유지)
assert.equal(
  seo.programTitle("2026년 공무원 맞춤형복지제도 운영계획", "2026-03-31"),
  "2026년 공무원 맞춤형복지제도 운영계획 개정 내용·적용 기준",
);
assert.equal(
  seo.programTitle("맞춤형복지 시스템 매뉴얼", "2026-03-10", "프로그램/서비스(서비스) / 년"),
  "맞춤형복지 시스템 매뉴얼 개정 내용·적용 기준 (2026)",
);

console.log("headline-1219: ok");
