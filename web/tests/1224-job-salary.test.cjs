// 2026-12-24 점검 — pen_job:1187307 급여 "시간당 금 30,000원" (JobPosting.baseSalary)
//   node tests/1224-job-salary.test.cjs
const assert = require("node:assert/strict");
const { lib } = require("./_load-ts.cjs");

const J = lib("job-posting");

// 라이브 '얼마' 문구: "프로그램 위탁료 시간당 금 30,000원(45분 수업 기준) · 주당 2시간"
const pay = J.baseSalaryOf("프로그램 위탁료 시간당 금 30,000원(45분 수업 기준) · 주당 2시간");
assert.ok(pay, "단위와 숫자 사이 '금'이 있어도 시급을 읽는다");
assert.deepEqual(pay.value, { "@type": "QuantitativeValue", value: 30000, unitText: "HOUR" });

// 기존 표기들은 그대로 읽는다
assert.equal(J.baseSalaryOf("강사료 시간당(45분) 35,000원").value.value, 35000);
assert.equal(J.baseSalaryOf("시간당 30,000원").value.unitText, "HOUR");
assert.equal(J.baseSalaryOf("1차시당 30,000원").value.value, 30000);
// 너무 작은 값은 여전히 급여가 아니다
assert.equal(J.baseSalaryOf("시간당 금 3,000원"), null);

// JobPosting 구조화 데이터에도 baseSalary 가 실린다
const ld = J.jobPostingJsonLd(
  {
    region: "부산",
    organization: "부산광역시교육청",
    datePosted: "2026-12-23",
    url: "https://edu.mmooaa.com/post/pen-job-1187307",
    sourceCode: "pen_job",
    title: "2027학년도 연천중학교 자유학기 개인위탁 운영자 채용 공고",
    sourceId: "pen-job-1187307",
    validThrough: "2026-12-28",
    amount: "프로그램 위탁료 시간당 금 30,000원(45분 수업 기준) · 주당 2시간",
    target: "해당 분야 전문 능력 또는 자격증 소지자",
  },
  "2026-12-24",
);
assert.equal(ld.baseSalary.value.value, 30000);
assert.equal(ld.baseSalary.value.unitText, "HOUR");

console.log("1224-job-salary: ok");
