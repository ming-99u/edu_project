-- 2026-12-24 — 교원모아 pen_job:1187309 신청기간 교정 (동인고 기간제교사 4명)
--
-- 왜:
--   게시판 본문 "3. 원서 접수 기간: 2026.12.23.(수)~2027.1.6.(수)" 를 파서가 그대로 읽어
--   apply_start=2026-12-23 · apply_end=2027-01-06 · deadline=2027-01-06 으로 저장됐다.
--   그런데 같은 글의 게시판 접수기간 필드(2026/12/23 ~ 2027/01/05)와 첨부 공고문
--   "7. 원서 접수 / 가. 기간 : 2026.12.24.(목요일) ~ 2027.1.5.(화요일)까지" 가 1/5 마감을 가리킨다.
--   1.6.은 공고문의 "1차 합격자 발표" 날짜다.
--   라이브: 상단 신청기간 "2027년 1월 6일까지" · D-13 · JobPosting.validThrough 2027-01-06 ·
--   /api/programs 마감일 2027-01-06 (하루 늦어 이용자가 마감 뒤 지원할 위험).
--
-- 코드 수정(PR):
--   · pipeline/src/edu_data/sources/egov_board.py — 게시판 '접수기간' 필드를 읽어 본문 문장과 다르면
--     필드를 우선하고 extra.date_conflict 에 남긴다.
--   · pipeline/src/edu_data/pipeline.py — 첨부 공고문의 접수·신청 라벨 기간이 게시판 기간과
--     가깝게(14일 이내) 어긋나면 첨부 공고문을 우선하고 extra.date_conflict.chosen='attachment' 로 남긴다.
--   적용 뒤 다음 재가공/배포에서 상세·JSON-LD·/open 이 자동으로 2026-12-24~2027-01-05 로 바뀐다.
--
-- 실행: 머지·배포 뒤 Supabase 대시보드 → SQL Editor 에서 한 번 실행한다(멱등 — 이미 고쳐졌으면 0행).
--   피클은 DB 를 직접 고치지 않는다 — 운영자가 이 파일을 실행한다.
-- ※ content_hash 는 건드리지 않는다.

begin;

update public.edu_programs
   set apply_start = '2026-12-24',
       apply_end   = '2027-01-05',
       deadline    = '2027-01-05'
 where id = 'pen_job:1187309'
   and (apply_start is distinct from '2026-12-24'
        or apply_end is distinct from '2027-01-05'
        or deadline is distinct from '2027-01-05')
returning id, apply_start, apply_end, deadline;

-- 확인용 (실행 뒤 눈으로 볼 때)
select id, apply_start, apply_end, deadline, status
  from public.edu_programs
 where id = 'pen_job:1187309';

commit;
