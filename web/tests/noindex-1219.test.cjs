// 2026-12-19 점검 — ?cat=·?q= 필터/검색 주소는 서버가 같은 목록 HTML 을 주므로 noindex, follow 를 붙인다.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

(async () => {
  const mod = await import(pathToFileURL(path.join(__dirname, "../edge-cache-rules.mjs")).href);
  const { duplicateQueryHeader } = mod;
  const u = (s) => new URL(s);

  // 필터·검색 주소 — 같은 목록을 다시 그리는 쿼리라 색인에서 뺀다
  for (const url of [
    "https://edu.mmooaa.com/?cat=%EB%B3%B5%EB%AC%B4%C2%B7%ED%9C%B4%EA%B0%80",
    "https://edu.mmooaa.com/?q=%EC%97%B0%EA%B0%80",
    "https://edu.mmooaa.com/?sort=deadline",
    "https://edu.mmooaa.com/?aud=teacher",
    "https://edu.mmooaa.com/?region=%EB%B6%80%EC%82%B0&all=1",
    "https://edu.mmooaa.com/region/%EB%B6%80%EC%82%B0?cat=%EB%B3%B5%EB%AC%B4%C2%B7%ED%9C%B4%EA%B0%80",
    "https://edu.mmooaa.com/open?q=%EC%97%B0%EA%B0%80",
    "https://edu.mmooaa.com/latest?cat=x",
    "https://edu.mmooaa.com/category/welfare?q=x",
  ]) {
    assert.equal(duplicateQueryHeader(u(url)), "noindex, follow", url);
  }

  // 조건 없는 깨끗한 주소는 그대로 색인한다
  for (const url of [
    "https://edu.mmooaa.com/",
    "https://edu.mmooaa.com/open",
    "https://edu.mmooaa.com/latest",
    "https://edu.mmooaa.com/region/%EB%B6%80%EC%82%B0",
    "https://edu.mmooaa.com/category/welfare",
  ]) {
    assert.equal(duplicateQueryHeader(u(url)), null, url);
  }

  // 상세·계산기·필터와 무관한 쿼리는 건드리지 않는다
  for (const url of [
    "https://edu.mmooaa.com/post/pen-job-1186897?q=x",
    "https://edu.mmooaa.com/calculator/welfare?office=%EC%84%9C%EC%9A%B8",
    "https://edu.mmooaa.com/?utm_source=x",
  ]) {
    assert.equal(duplicateQueryHeader(u(url)), null, url);
  }

  // worker 가 실제로 머리표를 붙이는지 — 규칙을 불러 응답을 감싼다
  const edge = fs.readFileSync(path.join(__dirname, "../edge-cache.mjs"), "utf8");
  assert.match(edge, /import \{ duplicateQueryHeader \} from "\.\/edge-cache-rules\.mjs";/);
  assert.match(edge, /X-Robots-Tag/);
  assert.match(edge, /withNoindex/, "캐시를 건너뛰는 응답에도 noindex 머리표를 붙인다");

  console.log("noindex-1219: ok");
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
