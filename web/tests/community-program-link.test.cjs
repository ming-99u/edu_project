// lib/community-links.ts — 내려간 자료를 가리키는 게시판 링크(404)를 지우는지 (node tests/community-program-link.test.cjs)
//
// 2026-12-02 라이브: /community 목록의 '경기도교육청, 학교 기간제·단시간근로자…' 글이
// /post/goe-press-2383700 으로 링크됐지만 그 자료는 404 였다. 글에 복사해 둔 program_slug 가
// 자료가 내려간 뒤에도 남아 있었기 때문이다.
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../lib/community-links.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText;
const mod = { exports: {} };
new Function('exports', 'require', 'module', code)(mod.exports, require, mod);
const { dropDeadProgramSlugs } = mod.exports;

const post = (over = {}) => ({
  id: 'p1',
  category: 'review',
  title: '제목',
  body: '',
  excerpt: '',
  author: '익명',
  mine: false,
  programId: 'prog-1',
  programName: '경기도교육청 소송비용 지원',
  programSlug: 'goe-press-2383700',
  tips: { outcome: null, duration: null, docs: null },
  commentCount: 0,
  createdAt: '2026-12-01T00:00:00Z',
  ...over,
});

// 자료가 살아 있고 slug 가 같으면 그대로 링크를 남긴다
const alive = new Map([['prog-1', 'goe-press-2383700']]);
const kept = dropDeadProgramSlugs([post()], alive);
assert.equal(kept[0].programSlug, 'goe-press-2383700');

// 자료가 내려갔으면(표에 없음) 링크만 지우고 자료명은 남긴다
const gone = dropDeadProgramSlugs([post()], new Map());
assert.equal(gone[0].programSlug, null, '없는 자료 링크는 지운다');
assert.equal(gone[0].programName, '경기도교육청 소송비용 지원', '자료명은 글자로 남긴다');
assert.equal(gone[0].title, '제목', '나머지 글 내용은 그대로');

// slug 가 바뀌었으면 새 slug 로 바꾼다(자료 주소가 바뀐 경우)
const renamed = dropDeadProgramSlugs([post()], new Map([['prog-1', 'goe-press-9999999']]));
assert.equal(renamed[0].programSlug, 'goe-press-9999999');

// programId 가 없는 옛 글은 링크를 지운다(확인할 수 없으므로 404 위험을 남기지 않는다)
const orphan = dropDeadProgramSlugs([post({ programId: null })], alive);
assert.equal(orphan[0].programSlug, null);

// 링크가 없던 글은 건드리지 않는다
const plain = post({ programSlug: null, programName: null, programId: null });
assert.equal(dropDeadProgramSlugs([plain], new Map())[0], plain);

// ── 현장 팁(후기)도 같은 규칙 — 카드의 program_slug 가 죽은 링크를 만들지 않는다 ──
// 2026-12-02 라이브: 게시판 글을 고친 뒤에도 /community '현장 후기·신청 팁' 카드가
// /post/goe-press-2383700(404) 으로 링크됐다 — 후기 행에 남은 program_slug 때문.
const { dropDeadReviewSlugs } = mod.exports;
const tip = (over = {}) => ({
  id: 'r1',
  program_id: 'prog-1',
  program_name: '경기도교육청 소송비용 지원',
  program_slug: 'goe-press-2383700',
  headline: '제목',
  body: '',
  ...over,
});

assert.equal(dropDeadReviewSlugs([tip()], new Map([['prog-1', 'goe-press-2383700']]))[0].program_slug, 'goe-press-2383700');
const deadTip = dropDeadReviewSlugs([tip()], new Map())[0];
assert.equal(deadTip.program_slug, null, '내려간 자료 링크는 지운다');
assert.equal(deadTip.program_name, '경기도교육청 소송비용 지원', '자료명은 글자로 남긴다');
assert.equal(dropDeadReviewSlugs([tip()], new Map([['prog-1', 'goe-press-9999999']]))[0].program_slug, 'goe-press-9999999');
assert.equal(dropDeadReviewSlugs([tip({ program_id: null })], new Map([['prog-1', 'goe-press-2383700']]))[0].program_slug, null);
const plainTip = tip({ program_slug: null });
assert.equal(dropDeadReviewSlugs([plainTip], new Map())[0], plainTip, '링크 없던 팁은 그대로');

console.log('community program link checks passed');
