-- 2026-12-21 — 교원모아 취소 오탐으로 내려간 공고 1건 복구 (동성초 사무직원 재공고)
--
-- 왜: pen_job:1186900 은 접수 2026-12-21 09:00 ~ 12-24 14:00 인데, 첨부의 제재 조항
--     "…채용을 정지 또는 무효로 하며, 합격을 취소합니다."가 cancel.detect 에 걸려
--     status='expired' 로 내려갔다(extra.cancel_hint 에 근거가 남았다).
--     같은 수집에서 제목("…채용 재")·문의처("하시기 바랍니다.")도 깨져 저장됐다.
--
-- 코드 수정:
--   · pipeline/src/edu_data/cancel.py — 제재(징계) 문맥은 취소로 보지 않는다
--   · pipeline/src/edu_data/plain.py — "재공고"의 "공고"를 떼지 않는다
--   · pipeline/src/edu_data/sources/egov_board.py — 문의처는 전화·이메일·☎·부서가 있을 때만
-- 실행: 머지·배포 뒤 Supabase 대시보드 → SQL Editor 에서 한 번 실행한다(멱등 — 이미 고쳐졌으면 0행).
--   피클은 DB 를 직접 고치지 않는다 — 운영자가 이 파일을 실행한다.
--
-- ※ content_hash 는 건드리지 않는다.
--   (본문 지문이 그대로면 edu_upsert_program 이 name·contact 를 덮지 않으므로, 이 행만 여기서 바로잡는다)
-- ※ 2026-12-22 보충: 상세 화면 제목은 guide.headline 을 먼저 읽는다(web/app/post/[slug]/page.tsx).
--   12-21 배포 때 SQL 만으로는 제목이 "…채용 재"로 남아 같은 행에 보충 update 를 한 번 더 실행했다.
--   실제로 적용된 내용을 이 파일에 함께 적어 둔다(멱등 — 이미 고쳐졌으면 0행).

begin;

update public.edu_programs
   set status = 'published',
       name = '학교법인 인산학원(동성초등학교) 사무직원(교육행정 9급) 채용 재공고',
       contact = '동성초등학교 행정실(☎ 051-803-8987, 내선 902)',
       extra = coalesce(extra, '{}'::jsonb) - 'cancel_hint'
 where id = 'pen_job:1186900'
   and status = 'expired'
returning id, status, name, contact;

-- 12-21 보충 update 와 같은 내용 — guide.headline 이 깨진 제목일 때만 고친다
update public.edu_programs
   set guide = jsonb_set(
         guide,
         '{headline}',
         to_jsonb('학교법인 인산학원(동성초등학교) 사무직원(교육행정 9급) 채용 재공고'::text),
         true
       )
 where id = 'pen_job:1186900'
   and guide->>'headline' = '학교법인 인산학원(동성초등학교) 사무직원(교육행정 9급) 채용 재'
returning id, guide->>'headline' as headline;

-- 확인: 공개(published)·제목 "…채용 재공고"·문의처에 전화번호·guide.headline 정상·extra 에 cancel_hint 없음
select id, status, name, contact, apply_start, apply_end, guide->>'headline' as headline,
       (extra ? 'cancel_hint') as has_cancel_hint
  from public.edu_programs
 where id = 'pen_job:1186900';

commit;
