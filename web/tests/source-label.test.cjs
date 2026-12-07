/**
 * 출처 라벨 표가 수집 소스 전체를 덮는지 — 내부 키(pen_job)가 화면에 나가지 않게.
 *
 * 2026-12-07: 수집 소스를 늘릴 때 SOURCE_LABEL(web/lib/program-contact.ts)에 코드를 더하지 않아
 * 상세·다운로드 페이지에 "출처: pen_job"·"pen_job 자료 기준입니다"가 그대로 보였다.
 * 파이프라인 소스 목록(pipeline/src/edu_data/sources/__init__.py)의 code= 값을 읽어 대조한다.
 * 이 파일은 DB·Next 를 모르는 표만 읽는다(tests/_load-ts.cjs 로 ts 를 그대로 불러온다).
 */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const load = require("./_load-ts.cjs");

const ROOT = path.resolve(__dirname, "..", "..");
const { SOURCE_LABEL, sourceLabel } = load.lib("program-contact");

const sourceFile = fs.readFileSync(
  path.join(ROOT, "pipeline", "src", "edu_data", "sources", "__init__.py"),
  "utf8",
);
const codes = [...sourceFile.matchAll(/code="([a-z0-9_]+)"/g)].map((m) => m[1]);

assert.ok(codes.length >= 10, `소스 코드를 읽지 못했습니다: ${codes.length}건`);

for (const code of codes) {
  const label = SOURCE_LABEL[code];
  assert.ok(label, `SOURCE_LABEL 에 '${code}' 표시 이름이 없습니다`);
  assert.ok(!label.includes("_"), `'${code}' 표시 이름에 내부 키가 남았습니다: ${label}`);
  assert.equal(sourceLabel(code), label);
}

// 모르는 코드는 빈칸으로 숨기지 않고 그대로 보여 준다(예전 동작 유지)
assert.equal(sourceLabel("some_new_source"), "some_new_source");
assert.equal(sourceLabel(null), undefined);

console.log(`source-label: ok (${codes.length}개 소스)`);
