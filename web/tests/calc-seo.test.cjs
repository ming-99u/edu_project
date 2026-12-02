// lib/calc-seo.ts — 계산기 구조화 데이터 (node tests/calc-seo.test.cjs)
//
// 지키려는 것
//  1) 세 계산기 모두 WebApplication + FAQPage + BreadcrumbList 를 갖는다
//  2) FAQ 는 화면에 실제로 보이는 질문·답과 같다(최소 2개, 빈 답 없음)
//  3) 주소는 넘긴 사이트 주소로 만든다 (도메인이 바뀌어도 이 파일을 고치지 않게)
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib/calc-seo.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText;
const m = { exports: {} };
new Function('exports', 'require', 'module', code)(m.exports, require, m);
const S = m.exports;

const SITE = { url: 'https://edu.mmooaa.com', name: '교원모아' };

for (const key of ['welfare', 'leave', 'childcare']) {
  const seo = S.CALCULATOR_SEO[key];
  assert.ok(seo, `${key} 설정이 있어야 한다`);
  assert.ok(seo.slug.startsWith('/calculator/'));
  assert.ok(seo.description.length > 40, `${key} 설명이 있다`);
  assert.ok(seo.faq.length >= 2, `${key} FAQ 2개 이상`);
  for (const item of seo.faq) {
    assert.ok(item.q.trim().length > 5 && item.a.trim().length > 10, `${key} FAQ 문장이 비지 않는다`);
  }

  const ld = S.calculatorJsonLd(key, SITE);
  assert.equal(ld['@context'], 'https://schema.org');
  const types = ld['@graph'].map((node) => node['@type']);
  assert.ok(types.includes('WebApplication'), `${key} WebApplication`);
  assert.ok(types.includes('FAQPage'), `${key} FAQPage`);
  assert.ok(types.includes('BreadcrumbList'), `${key} BreadcrumbList`);

  const app = ld['@graph'].find((node) => node['@type'] === 'WebApplication');
  assert.equal(app.url, `${SITE.url}${seo.slug}`);
  assert.equal(app.offers.price, 0);
  assert.equal(app.isAccessibleForFree, true);

  const faq = ld['@graph'].find((node) => node['@type'] === 'FAQPage');
  assert.equal(faq.mainEntity.length, seo.faq.length);
  assert.equal(faq.mainEntity[0]['@type'], 'Question');
  assert.equal(faq.mainEntity[0].acceptedAnswer['@type'], 'Answer');
}

// ── 결과 아래 "내 교육청 자료" 안내 문구는 계산기가 고른 교육청을 따라간다 ──
// 2026-12-02 라이브: ?office=경기로 들어가도 "서울교육청의 운영지침…" 이라고 나왔다(초기값 사용).
const relatedSrc = fs.readFileSync(path.join(__dirname, '../components/CalcRelatedPrograms.tsx'), 'utf8');
assert.ok(relatedSrc.includes('office ?? picked'), '계산기가 고른 교육청(office)이 기준이어야 한다');
assert.ok(!/\{picked \? .*교육청/.test(relatedSrc), '안내 문구가 selected 초기값(picked)을 쓰면 안 된다');

console.log('calc-seo: ok');
