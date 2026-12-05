// 첨부 원문 덤프 판별 (lib/attachment-body.ts) — 옛 본문을 펼치지 않고 해설·발췌로 대신하는 기준.
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');

function load(rel) {
  const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, rel), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;
  const mod = { exports: {} };
  new Function('exports', 'require', 'module', code)(mod.exports, require, mod);
  return mod.exports;
}

const { isAttachmentDump, DUMP_PARAGRAPH_CHARS } = load('../lib/attachment-body.ts');

// 정리된 본문 — 제목·불릿·짧은 문단
const clean =
  '<h3>적용 대상</h3><p>충청북도교육감 소속 공무원</p><ul><li>1,000점을 배정합니다.</li></ul>';
assert.equal(isAttachmentDump(clean), false);

// 한 문단이 800자를 넘는 첨부 덤프
const long = '<p>' + '아주 긴 문장입니다. '.repeat(Math.ceil(DUMP_PARAGRAPH_CHARS / 9)) + '</p>';
assert.equal(isAttachmentDump(long), true);
assert.equal(DUMP_PARAGRAPH_CHARS, 800);

// 목차 점선
assert.equal(isAttachmentDump('<p>Ⅰ. 적용 대상 ····················· 1</p>'), true, '목차 점선');
// 쪽 번호 — 문단 안에 섞여 있어도 줄 하나면 잡는다
assert.equal(isAttachmentDump('<p>본문</p><p>- 12 -</p><p>다음</p>'), true, '쪽 번호');
// 파일명 머리
assert.equal(isAttachmentDump('<p>[★2026년 지침(누리집).pdf]</p>'), true, '파일명 머리');

// 본문이 없으면 덤프가 아니다
assert.equal(isAttachmentDump(''), false);
assert.equal(isAttachmentDump(null), false);

// 진짜 문장이 길게 이어지는 글(800자 미만)은 덤프가 아니다 — 정상 글을 숨기지 않는다
assert.equal(isAttachmentDump('<p>' + '이 문장은 정상입니다. '.repeat(30) + '</p>'), false);

console.log('attachment-body dump checks passed');

// ── 옛 덤프 본문을 화면용으로 다시 정리 (cleanAttachmentBody) ─────────────
const { cleanAttachmentBody, CLEAN_BODY_LIMIT } = load('../lib/attachment-body.ts');

// 문단·줄바꿈이 사라져 <p> 하나에 8,000자가 들어 있는 실제 덤프 모양
const oneLine =
  '<p>[★2026년 유연근무제 운영지침(2025.09.누리집).pdf] 2026년 유연근무제 운영지침 2025. 9. 총무과 차 례 ' +
  'Ⅰ. 관련 근거 ························· 1 Ⅱ. 기본 방침 ························· 1 - 1 - ' +
  'Ⅰ 관련 근거 ❍ 「지방공무원 복무규정」 제2조, 제3조 ❍ 「전자정부법」 제32조제3항 ' +
  'Ⅱ 기본 방침 ❍ 대국민 행정서비스에 차질이 없는 범위 내에서 시행한다. ❍ 유연근무 이용자에 대한 불이익을 금지한다.</p>';
const cleaned = cleanAttachmentBody(oneLine);
assert.ok(cleaned.length > 100, cleaned);
assert.ok(!cleaned.includes('.pdf]'), '파일명 머리를 걷어낸다');
assert.ok(!cleaned.includes('····'), '목차 점선을 걷어낸다');
assert.ok(!cleaned.includes('- 1 -'), '쪽 번호를 걷어낸다');
assert.ok(cleaned.includes('복무규정'), '내용은 남긴다');
assert.ok(cleaned.includes('<h3>') || cleaned.includes('<p>'), '제목/문단으로 나눈다');

// 1,500자에서 끊는다 — 본문 글자 수 기준
const longDump = '<p>' + Array.from({ length: 120 }, (_, i) => `조항 ${i + 1}번째 내용은 이렇게 이어집니다.`).join(' ') + '</p>';
const limited = cleanAttachmentBody(longDump);
const textOnly = limited.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
assert.ok(textOnly.length <= CLEAN_BODY_LIMIT + 120, `본문 ${textOnly.length}자`);
assert.ok(limited.endsWith('</p>'), '문단으로 끝난다');

// 표 행 조각은 첫 칸만
const tabled = cleanAttachmentBody('<p>소득 70% 이하인 분은 신청할 수 있습니다. | 북한이탈주민등록확인서 | X | 시·군·구청</p>');
assert.ok(tabled.includes('소득 70% 이하인 분은 신청할 수 있습니다.'));

console.log('attachment-body clean checks passed');
