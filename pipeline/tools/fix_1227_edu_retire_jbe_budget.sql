-- 2026-12-27 — 교원모아 jbe_budget(전북특별자치도교육청 재무과 부서자료실) 은퇴 — 소스 상태 행 정리
--
-- 왜:
--   www.jbe.go.kr 은 TLS 핸드셰이크 뒤 요청을 보내면 응답 없이 연결을 끊는다(RemoteDisconnected).
--   12월 내내 21일 연속 실패·성공 기록 0건이었고, 라이브 /api/stats 의 edu_source_status 에
--   jbe_budget 행이 failed · consecutive_failures=21 · last_success=null 로 남아 있었다.
--   /llms.txt 머리말에도 "출처 13곳 중 12곳 정상 수집 · 수집 제한: 전북특별자치도교육청 재무과
--   부서자료실(jbe_budget) 연속 21일 실패, 성공 기록 없음" 이 그대로 노출되고 있었다.
--
-- 사용자 결정 (2026-12-27): "기존 건만 유지하고 나머지는 은퇴"
--   · jbe_budget 은 소스로는 은퇴한다 — 수집 목록(SOURCES)에서 빼고, 매일 아침 수집·경고·
--     소스 상태 집계(/llms.txt · /api/stats · /admin)에서 빠진다.
--   · 이미 공개된 글 1건 — jbe_budget:1140057 "2026년도 공무원 주택임차비 지원 계획"
--     (/post/jbe-budget-1140057) — 은 그대로 공개 유지한다. jbe_budget 글은 이 1건뿐이다.
--     pipeline.RETIRE_PRESERVE_IDS = {"jbe_budget:1140057"} 로 retire_orphan_sources 가 내리지 않으며,
--     이 파일에도 edu_programs 를 건드리는 UPDATE 는 두지 않는다.
--
-- 코드 수정(PR):
--   · pipeline/src/edu_data/sources/__init__.py — SOURCES 에서 jbe_budget 제거(은퇴).
--   · pipeline/src/edu_data/pipeline.py — RETIRE_PRESERVE_IDS 로 기존 공개 글 1건 보존.
--   · web/lib/program-contact.ts ACTIVE_SOURCES — 수집 상태(edu_source_status)를 읽을 때 지금
--     수집 중인 12곳만 보여 준다. /llms.txt · /api/stats · /admin 소스 상태에서 jbe_budget 행이
--     바로 빠진다(출처 12곳 중 12곳 정상 수집). web/lib/site.ts 발췌 문구는 전북 기존 자료 보존 안내.
--
-- 아래 SQL 은 DB 에 남은 jbe_budget 상태 행을 바로 정리하는 용도다(멱등 — 여러 번 실행해도 된다).
-- 실행: 머지·배포 뒤 Supabase 대시보드 → SQL Editor 에서 한 번 실행한다.
--   피클은 DB 를 직접 고치지 않는다 — 운영자가 이 파일을 실행한다.
-- ※ jbe_budget 의 edu_collect_runs 기록은 지난 실행 이력이라 남긴다.
-- ※ edu_programs 는 건드리지 않는다 — jbe_budget:1140057 은 published 로 유지.

begin;

delete from public.edu_source_status
 where source = 'jbe_budget'
returning source, status, consecutive_failures;

-- 확인용 (실행 뒤 눈으로 볼 때): 상태 행 12개(활성 소스만), jbe_budget:1140057 은 published 그대로
select source, status, last_success, consecutive_failures
  from public.edu_source_status
 order by source;

select id, slug, status
  from public.edu_programs
 where source = 'jbe_budget';

commit;
