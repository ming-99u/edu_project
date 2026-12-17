// 2026-12-17 점검 — 원문 공문 제목(70~98자) 대신 guide.headline 을 메타 제목·H1·JobPosting 에 먼저 쓴다.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const web = path.join(__dirname, '..');
const read = (p) => fs.readFileSync(path.join(web, p), 'utf8');

const page = read('app/post/[slug]/page.tsx');
assert.match(page, /guideHeadline\(program\.guide\)/, 'getPost 가 guide.headline 을 꺼낸다');
assert.match(page, /요약제목: guideHeadline\(program\.guide\)/, 'PostData.요약제목 에 넣는다');
assert.match(page, /const displayTitle = data\.요약제목 \|\| data\.제목/, 'metadata 제목은 요약 제목을 먼저 쓴다');
assert.match(page, /programTitle\(displayTitle/, 'programTitle 에 요약 제목을 넘긴다');
assert.match(page, /const displayTitle = post\.요약제목 \|\| post\.제목/, '본문도 요약 제목을 먼저 쓴다');
assert.match(page, /<Heading level=\{1\}>\s*\{displayTitle\}/, 'H1 이 요약 제목을 쓴다');
assert.match(page, /headline: post\.요약제목/, 'JobPosting 에 guide.headline 을 넘긴다');
assert.match(page, /sourceId: post\.원문ID/, 'JobPosting.identifier 에 출처 공고 번호를 넘긴다');

const job = read('lib/job-posting.ts');
assert.match(job, /identifier:\s*\{/, 'JobPosting 에 identifier 를 넣는다');
assert.match(job, /directApply: false/, '이 사이트에서 직접 접수하지 않는다');

const workflow = read('../.github/workflows/daily-collect.yml');
const docsWorkflow = read('../docs/workflows/daily-collect.yml');
assert.equal(workflow, docsWorkflow, '.github 와 docs/workflows 사본이 같아야 한다');
assert.match(workflow, /collect_result != 'skipped_retry_failed'/, '중복 실행 재시도 실패는 실행 실패로 남기지 않는다');
assert.match(workflow, /steps\.collect\.outputs\.collect_result == 'skipped_retry_failed'/, '경고 안내를 남긴다');

console.log('headline-1217: ok');
