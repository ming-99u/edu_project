-- 2026-12-20 — 교원모아 마감 지난 공개 글 정리 (지난 2행 만료)
--
-- 왜: expire_programs 가 apply_end 만 보고 내리던 탓에, apply_end 가 비고 deadline(YYYY-MM-DD)만
--     지난 공개 글 2행이 published 로 남아 있었다. 그래서 라이브 목록·/api/stats 는 61건인데
--     /admin('공개 중인 사업')은 63건으로 보였고, 목록 offset 0 이 30건이 아니라 29건이 됐다.
--
-- 코드 수정: pipeline/src/edu_data/supabase.py expire_programs 가 deadline 만 있는 행도 내린다.
-- 실행: 머지 뒤 Supabase 대시보드 → SQL Editor 에서 한 번 실행한다(멱등 — 이미 고쳐졌으면 0행).
--   피클은 DB 를 직접 고치지 않는다 — 운영자가 이 파일을 실행한다.
--
-- ※ content_hash·guide·deleted_at 은 건드리지 않는다 — 상세 주소는 그대로 열리고 '마감' 안내만 붙는다.

begin;

with today as (
  select to_char((now() at time zone 'Asia/Seoul')::date, 'YYYY-MM-DD') as d
),
stale as (
  select p.id
    from public.edu_programs p, today t
   where p.status = 'published'
     and p.deleted_at is null
     and (
       (p.apply_end is not null and p.apply_end < t.d)
       or (
         p.apply_end is null
         and p.deadline ~ '^\d{4}-\d{2}-\d{2}'
         and substr(p.deadline, 1, 10) < t.d
       )
     )
)
update public.edu_programs p
   set status = 'expired'
  from stale
 where p.id = stale.id
returning p.id, p.source, p.apply_start, p.apply_end, p.deadline, p.status;

-- 확인: 0행이어야 한다 (published/draft 이면서 마감 날짜가 지난 글)
select p.id, p.status, p.apply_end, p.deadline, p.name
  from public.edu_programs p,
       (select to_char((now() at time zone 'Asia/Seoul')::date, 'YYYY-MM-DD') as d) t
 where p.status in ('published', 'draft')
   and p.deleted_at is null
   and (
     (p.apply_end is not null and p.apply_end < t.d)
     or (p.apply_end is null and p.deadline ~ '^\d{4}-\d{2}-\d{2}' and substr(p.deadline, 1, 10) < t.d)
   )
 order by p.id;

commit;
