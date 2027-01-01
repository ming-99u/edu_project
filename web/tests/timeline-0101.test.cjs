// 2027-01-01 점검 — /timeline 하이드레이션 #418 (node tests/timeline-0101.test.cjs)
//
// TimelineBoard 가 오늘의 월·일을 new Date(`${today}T00:00:00+09:00`).getMonth()/getDate() 로 구했다.
// 빌드 러너(UTC)에서 2027-01-01 00:00~09:00 KST 는 아직 2026-12-31 이라 서버 HTML 은 "12월 — 이번 달",
// KST 브라우저는 "1월 — 이번 달" 을 그려 하이드레이션 #418(args[]=text) 이 났다.
// → 'YYYY-MM-DD' 문자열에서 월·일을 그대로 읽어 시간대와 무관하게 같은 값을 쓴다.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const { lib } = require("./_load-ts.cjs");

const season = lib("season");

// ① 'YYYY-MM-DD' 문자열 → 월·일 그대로
assert.deepEqual(season.monthDayOf("2027-01-01"), { month: 1, day: 1 });
assert.deepEqual(season.monthDayOf("2026-12-31"), { month: 12, day: 31 });
assert.deepEqual(season.monthDayOf("2027-06-05"), { month: 6, day: 5 });
assert.equal(season.monthDayOf(""), null, "빈 값은 null");
assert.equal(season.monthDayOf("2027-13-01"), null, "13월은 null");

// ② 어느 시간대에서 계산해도 같은 값 — 예전엔 러너 TZ(UTC)에서 2027-01-01 이 12월 31일이 됐다
for (const tz of ["UTC", "Asia/Seoul", "America/New_York"]) {
  const code = `const s=require(${JSON.stringify(path.join(__dirname, "_load-ts.cjs"))}).lib("season");` +
    `const r=s.monthDayOf("2027-01-01");console.log(r.month+"-"+r.day);`;
  const out = execFileSync(process.execPath, ["-e", code], { env: { ...process.env, TZ: tz }, encoding: "utf8" });
  assert.equal(out.trim(), "1-1", `${tz} 에서 2027-01-01 은 1월 1일`);
}

// ③ 회귀 방지 — TimelineBoard 는 로컬 TZ getMonth()/getDate() 로 오늘을 다시 계산하지 않는다
const board = fs.readFileSync(path.join(__dirname, "../components/TimelineBoard.tsx"), "utf8");
assert.doesNotMatch(board, /\.getMonth\(\)|\.getDate\(\)/, "TimelineBoard 에 로컬 TZ getMonth/getDate 가 없다");
assert.match(board, /monthDayOf\(today\)/, "today 문자열에서 월·일을 읽는다");

console.log("timeline-0101: ok");
