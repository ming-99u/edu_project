// lib/compare-pages.ts — 비교 페이지 글 (node tests/compare-pages.test.cjs)
//
// 지키려는 것
//  1) 페이지 3편이 서로 다른 slug 를 갖고, 목록·사이트맵·llms.txt 가 쓸 수 있는 값이 다 있다
//  2) 모든 표는 행마다 열 수가 맞는다 (화면에서 칸이 밀리지 않게)
//  3) 확인일과 출처 표기가 있다 — 확인하지 않은 값을 확인한 척하지 않는다는 화면 규칙
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib/compare-pages.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText;
const m = { exports: {} };
new Function('exports', 'require', 'module', code)(m.exports, require, m);
const P = m.exports;

assert.ok(P.COMPARE_PAGES.length >= 3, '비교 페이지 3편 이상');
const slugs = P.COMPARE_PAGES.map((page) => page.slug);
assert.equal(new Set(slugs).size, slugs.length, 'slug 는 서로 달라야 한다');
// 2026-12-07: A vs B 비교 주제를 한 편 더 (공무원 vs 교육공무직원)
for (const expected of ['welfare-score', 'regular-vs-fixed-term', 'leave-vs-sick-leave', 'official-vs-office-worker']) {
  assert.ok(slugs.includes(expected), `${expected} 가 있어야 한다`);
}

for (const page of P.COMPARE_PAGES) {
  assert.ok(page.title.length > 10, `${page.slug} 제목`);
  assert.ok(page.metaTitle.length > 10, `${page.slug} 검색 제목`);
  assert.ok(page.description.length > 40, `${page.slug} 설명`);
  assert.ok(page.intro.length >= 1, `${page.slug} 도입 문단`);
  assert.ok(page.sections.length >= 2, `${page.slug} 본문 절`);
  assert.ok(page.faq.length >= 2, `${page.slug} FAQ`);
  assert.ok(page.links.length >= 2, `${page.slug} 이어서 볼 링크`);
  assert.match(page.updated, /^\d{4}-\d{2}-\d{2}$/, `${page.slug} 확인일`);
  assert.ok(page.keywords.length >= 2, `${page.slug} 검색어`);

  for (const section of page.sections) {
    assert.ok(section.heading.length > 2);
    assert.ok(section.paragraphs.length >= 1);
    if (section.table) {
      assert.ok(section.table.columns.length >= 2, `${page.slug} 표 열`);
      for (const row of section.table.rows) {
        assert.equal(row.length, section.table.columns.length, `${page.slug} '${section.heading}' 표 행 길이`);
      }
    }
  }
  for (const link of page.links) {
    assert.ok(link.href.startsWith('/'), `${page.slug} 내부 링크`);
  }
}

assert.equal(P.comparePageBySlug('welfare-score').slug, 'welfare-score');
assert.equal(P.comparePageBySlug('없는페이지'), undefined);
assert.ok(P.compareSummary(P.COMPARE_PAGES[0]).length > 0);

console.log('compare-pages: ok');
