// lib/*.ts 를 CJS 로 읽는 테스트 공용 로더 (tests/*.test.cjs 에서만 쓴다)
// — 계산기 규칙처럼 lib 파일끼리 상대 import 로 이어진 코드를 그대로 불러오기 위한 것.
//   상대 경로 import 는 .ts 까지 따라가고, 그 밖의 import(@/…·패키지)는 실제 require 로 넘긴다.
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");

const cache = new Map();

function resolve(file) {
  const abs = path.resolve(file);
  for (const candidate of [abs, `${abs}.ts`, `${abs}.tsx`, path.join(abs, "index.ts")]) {
    if (fs.existsSync(candidate) && fs.statSync(candidate).isFile()) return candidate;
  }
  throw new Error(`TS 파일을 찾지 못했습니다: ${file}`);
}

function loadTs(file) {
  const target = resolve(file);
  if (cache.has(target)) return cache.get(target);
  const code = ts.transpileModule(fs.readFileSync(target, "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;
  const mod = { exports: {} };
  cache.set(target, mod.exports); // 순환 import 대비 — 평가 중에도 부분 exports 를 돌려준다
  const localRequire = (id) =>
    id.startsWith(".") ? loadTs(path.resolve(path.dirname(target), id)) : require(id);
  new Function("exports", "require", "module", code)(mod.exports, localRequire, mod);
  cache.set(target, mod.exports);
  return mod.exports;
}

module.exports = {
  loadTs,
  /** lib/<name>.ts 를 읽는다 */
  lib: (name) => loadTs(path.join(__dirname, "..", "lib", name)),
};
