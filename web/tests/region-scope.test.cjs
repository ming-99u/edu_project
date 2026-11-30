// lib/regions.ts — 시·도교육청 표기가 한 키로 모이는지 (node tests/region-scope.test.cjs)
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');
const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib/regions.ts'), 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
const mod = { exports: {} };
new Function('exports', 'require', 'module', code)(mod.exports, require, mod);

const { SIDO_LIST, SIDO_ALIASES, VALID_REGIONS, REGION_OPTIONS, normalizeSido, sidoAliases, educationOffice, regionLabel, regionHref } = mod.exports;

// 17개 시·도 + 전국
assert.equal(SIDO_LIST.length, 17, '17개 시·도교육청');
assert.equal(REGION_OPTIONS[0], '전국', '지역 필터 첫 칸은 전국');
assert.equal(REGION_OPTIONS.length, 18);
for (const s of SIDO_LIST) assert.ok(VALID_REGIONS.has(s) && SIDO_ALIASES[s], `SIDO_LIST 의 ${s} 는 SIDO_ALIASES 의 키여야 한다`);

// 표기 변형 → 약칭
assert.equal(normalizeSido('경기도교육청'), '경기');
assert.equal(normalizeSido('경기도'), '경기');
assert.equal(normalizeSido('제주특별자치도교육청'), '제주');
assert.equal(normalizeSido('전북특별자치도교육청'), '전북');
assert.equal(normalizeSido('교육부'), '전국');
assert.equal(normalizeSido('화성'), null);

// DB 조회 범위 — 어떤 표기로 들어와도 같은 별칭 묶음
assert.deepEqual(sidoAliases('충북'), ['충북', '충청북도교육청', '충청북도']);
assert.deepEqual(sidoAliases('충청북도교육청'), sidoAliases('충북'));
assert.deepEqual(sidoAliases('화성'), ['화성'], '모르는 값은 그대로 한 개');

// 화면 표시명·주소
assert.equal(educationOffice('경기'), '경기도교육청');
assert.equal(regionLabel('부산광역시교육청'), '부산광역시교육청');
assert.equal(regionHref('경기도교육청'), '/region/%EA%B2%BD%EA%B8%B0');

console.log('Regional key checks passed');
