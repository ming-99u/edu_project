-- 2026-12-26 — 교원모아 gne_biz:20260921090459902 마감일 교정 (경남교육청 2027년 교육공무직원 전보시행 계획)
--
-- 왜:
--   첨부 공고문의 경력 산정 사례 문장
--     "◼ A학교 2013.3.1.~ 2014.2.28.까지 (기간제, 대체 등) 1년 근무 후 퇴사(주15시간 이상)"
--   을 parse_deadline 이 마감일로 읽어 deadline = '2014-02-28' 로 저장됐다.
--   화면·JSON-LD(validThrough 2027-02-28)·/llms.txt 는 apply_end(2027-02-28)를 쓰므로 정상이고,
--   /api/programs 의 마감일 칸만 '2014-02-28' 이었다 — API 를 읽는 AI 에이전트가 틀린 마감일을 인용할 수 있다.
--   같은 글의 apply_start=2026-03-01 · apply_end=2027-02-28 은 첨부의
--     "대체인력 지원 기간: 2026.3.1.~2027.2.28."
--   에서 온 것으로, 두 연도가 모두 원문에 적혀 있어 연도 물림(오기)은 아니다(그대로 둔다).
--
-- 코드 수정(PR):
--   · pipeline/src/edu_data/normalize.py parse_deadline — 사례·예시 문맥(A학교·기간제·대체 등·근무 후·휴직 경력)과
--     "…까지의" 는 마감일 후보에서 건너뛴다.
--   · pipeline/src/edu_data/pipeline.py _sane_deadline — deadline 이 apply_start 보다 앞서면 apply_end 로 보정한다
--     (마감일은 접수 시작일보다 앞설 수 없다).
--   적용 뒤 다음 재수집·재가공에서 자동으로 deadline='2027-02-28' 이 된다. 아래 SQL 은 그 전에 바로 맞추는 용도다.
--
-- 실행: 머지·배포 뒤 Supabase 대시보드 → SQL Editor 에서 한 번 실행한다(멱등 — 이미 고쳐졌으면 0행).
--   피클은 DB 를 직접 고치지 않는다 — 운영자가 이 파일을 실행한다.
-- ※ content_hash 는 건드리지 않는다.

begin;

update public.edu_programs
   set deadline = '2027-02-28'
 where id = 'gne_biz:20260921090459902'
   and apply_end = '2027-02-28'
   and deadline is distinct from '2027-02-28'
   and (apply_start is null or deadline < apply_start)
returning id, apply_start, apply_end, deadline;

-- 확인용 (실행 뒤 눈으로 볼 때)
select id, apply_start, apply_end, deadline, status
  from public.edu_programs
 where id = 'gne_biz:20260921090459902';

commit;
