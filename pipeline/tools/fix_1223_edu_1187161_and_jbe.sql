-- 2026-12-23 — 교원모아 신청기간 오추출 1건 교정 + 전북 jbe_budget 연속 실패 일수 보정
--
-- 1) pen_job:1187161 (2027학년도 감만중학교 학교스포츠클럽 강사 채용)
--    왜: 게시판 본문이 "3. 채용 기간 : 2027.3.1.~2028.2.29." 뿐이라 그 계약기간이 신청 기간으로
--        잡혀 apply_start=2027-03-01 · apply_end=2028-02-29 · deadline=2028-02-29 가 됐다.
--        실제 접수는 첨부 공고문 "5 | | 응시원서 접수 / 가. 기간: 2026년 12월 21일(월) ~ 12월 28일(월) 12:00".
--        라이브: 상세 "2028년 2월 29일까지"·D-433 · JSON-LD validThrough 2028-02-29 ·
--        /open "7일 안 마감 14 · 그 뒤 마감 4"(실제 15 · 3).
--
--    코드 수정:
--      · pipeline/src/edu_data/normalize.py — _best_period 가 계약·근무·채용 라벨 구간
--        (채용공고 제외)을 신청 기간 후보에서 뺀다. parse_application_period 는 항목 경계부터
--        라벨을 넓게 읽어 "응시원서 접수" 아래 "가. 기간:" 을 잡는다.
--    적용 뒤: 다음 재가공/배포에서 상세·JSON-LD·/open 이 자동으로 2026-12-21~12-28 로 바뀐다.
--
-- 2) edu_source_status.jbe_budget consecutive_failures 20 → 17
--    왜: 실제 실패 12-06~12-23 = 17일인데, source_status_of select 에 last_attempt 가 빠져
--        "같은 날 재시도는 +0" 가드가 늘 None 을 받았고 apply-refined 가 하루 두 번 불려 +2 씩 늘었다
--        (16 → 18 → 20). /llms.txt "연속 20일 실패" 로 인용되고 있다.
--    코드 수정: pipeline/src/edu_data/supabase.py source_status_of select 에 last_attempt 추가.
--    ※ last_attempt 는 건드리지 않는다 — 다음 실패가 같은 날이면 +0, 다음 날이면 +1 로 18 이 된다.
--
-- 실행: 머지·배포 뒤 Supabase 대시보드 → SQL Editor 에서 한 번 실행한다(멱등 — 이미 고쳐졌으면 0행).
--   피클은 DB 를 직접 고치지 않는다 — 운영자가 이 파일을 실행한다.
-- ※ content_hash 는 건드리지 않는다.

begin;

update public.edu_programs
   set apply_start = '2026-12-21',
       apply_end   = '2026-12-28',
       deadline    = '2026-12-28'
 where id = 'pen_job:1187161'
   and (apply_start is distinct from '2026-12-21'
        or apply_end is distinct from '2026-12-28'
        or deadline is distinct from '2026-12-28')
returning id, apply_start, apply_end, deadline;

update public.edu_source_status
   set consecutive_failures = 17,
       updated_at = now()
 where source = 'jbe_budget'
   and status = 'failed'
   and consecutive_failures > 17
returning source, status, consecutive_failures, last_attempt;

-- 확인: 1187161 신청기간 2026-12-21 ~ 2026-12-28 · jbe_budget 연속 실패 17일
select id, apply_start, apply_end, deadline, status
  from public.edu_programs
 where id = 'pen_job:1187161';

select source, status, consecutive_failures, last_attempt, last_success
  from public.edu_source_status
 where source = 'jbe_budget';

commit;
