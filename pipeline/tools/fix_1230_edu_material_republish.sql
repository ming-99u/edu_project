-- 2026-12-30 — 교원모아 자료형(지침) 글 재공개 (멱등 · 운영자가 실행)
--
-- 왜: expire_programs 가 deadline 만 보고 내리던 규칙(2026-12-20)이 **자료형(지침·서식)** 글까지 내렸다.
--     자료형의 deadline 은 신청 마감이 아니라 **청구 마감**이다(예: "자율항목 복지점수 청구 마감: 2026. 12. 15.").
--     지났다고 자료를 폐기할 것이 아니고, 웹 `/open` 은 이 경우를 따로 받도록 만들어져 있다
--     (web/lib/open-hub.ts claimDeadlineOf · pastClaim — "청구 마감이 지난 자료").
--     그런데 DB 가 status='expired' 로 내려 버려 목록·API·사이트맵·llms 에서 통째로 사라졌다.
--     · 맞춤형복지 8건 → 6건, 서울 자료 0건 (2026-12-30 점검 실측)
--
-- 대상 3건 (현재 모두 status='expired', guide.doc_type 은 material/form)
--   · cbe_welfare:1569968            2026년 충북 공무원 맞춤형복지 운영계획 — 청구 12. 15.
--   · jje_hr:1465147                 제주교육청 2026 맞춤형 복지 — 기본 950점, 청구 12. 15.
--   · sen_welfare:20260324135215163  서울 공무원·기간제교원 2026 맞춤형복지 — 청구 12. 2.
--
-- 코드: pipeline/src/edu_data/supabase.py expire_programs / _expired_deadline_ids
--       — deadline 내림에서 doc_type ∈ (material, form) 을 제외한다(같은 PR).
--       저장된 doc_type 이 없는 글은 제목 규칙(refine.doc_kind)으로 판단한다.
-- 실행: 머지·배포 뒤 Supabase 대시보드 → SQL Editor 에서 한 번 실행한다(멱등 — 이미 공개면 0행).
--   피클은 DB 를 직접 고치지 않는다 — 운영자가 이 파일을 실행한다.
--
-- ※ status 만 바꾼다. content_hash·guide·deleted_at·마감일은 건드리지 않는다.
--   DELETE·DROP·TRUNCATE 없음.
-- ※ 새 글을 SQL 로 공개하지 않는다(AGENTS.md). 이 3건은 이미 해설·검수를 거쳐 공개돼 있던 글을
--   만료 규칙(12-20)이 잘못 내린 것이라 되돌리는 것이다 — pending 글을 published 로 올리는 SQL 이 아니다.

begin;

-- ① 적용 전 확인 — 지금 상태 (expired 이고 자료형이면 복구 대상)
select id, name, status, deadline, apply_end, guide->>'doc_type' as doc_type
  from public.edu_programs
 where id in (
         'cbe_welfare:1569968',
         'jje_hr:1465147',
         'sen_welfare:20260324135215163'
       )
 order by id;

-- ② 재공개 — 현재 expired + 자료형(material·form) + 지우지 않은 글일 때만
update public.edu_programs
   set status = 'published'
 where id in (
         'cbe_welfare:1569968',
         'jje_hr:1465147',
         'sen_welfare:20260324135215163'
       )
   and status = 'expired'
   and deleted_at is null
   and coalesce(guide->>'doc_type', '') in ('material', 'form')
returning id, name, status, deadline, guide->>'doc_type' as doc_type;

-- ③ 확인 — 세 글이 published 이고 doc_type 이 material/form 인지
select id, status, deadline, apply_end, guide->>'doc_type' as doc_type
  from public.edu_programs
 where id in (
         'cbe_welfare:1569968',
         'jje_hr:1465147',
         'sen_welfare:20260324135215163'
       )
 order by id;

-- ④ 확인(참고) — 앞으로 코드가 내리지 않아야 할 자료형 중 마감이 지난 공개 글
--    (이 목록은 그대로 두는 것이 맞다 — /open '청구 마감이 지난 자료'가 받는다)
select id, name, status, deadline, guide->>'doc_type' as doc_type
  from public.edu_programs
 where status = 'published'
   and deleted_at is null
   and coalesce(guide->>'doc_type', '') in ('material', 'form')
   and deadline ~ '^\d{4}-\d{2}-\d{2}'
   and substr(deadline, 1, 10) < to_char((now() at time zone 'Asia/Seoul')::date, 'YYYY-MM-DD')
 order by deadline;

commit;
