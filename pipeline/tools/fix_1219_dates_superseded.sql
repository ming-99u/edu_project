-- 2026-12-19 — 교원모아 공개 공고 2건 DB 교정 (장평중 연도 오기 · 상당중 구 공고 마감)
--
-- 실행: 머지 뒤 Supabase 대시보드 → SQL Editor 에서 한 번 실행한다(멱등 — 이미 고쳐졌으면 0행).
--   피클은 DB 를 직접 고치지 않는다 — 운영자가 이 파일을 실행한다.
--
-- ① pen_job:1186897 (장평중학교 학교스포츠클럽 강사)
--    공고문이 해를 2027로 잘못 적어 apply_start 2027-12-18 · apply_end 2027-12-22 ·
--    deadline 2027-12-22 (D-368) 로 저장됐다. 같은 공고문의 요일 표기(12.23(수)·12.24(목))가
--    2026년과 맞으므로 2026년으로 바로잡는다.
--    코드 수정(normalize._correct_typo_year)이 다음 수집부터 같은 보정을 한다.
--
-- ② pen_job:1186789 (상당중학교 자유학기제 주제선택 개인위탁 운영자 — 12-16 공고)
--    수정 공고 pen_job:1186907(2026-12-24 마감)이 공개돼 있다. 옛 공고는 목록·검색·사이트맵에서
--    빠지고 상세에만 '마감' 안내로 남도록 status='expired' 로 내린다.
--
-- ③ pen_job:1186664 (성모여자고등학교 기간제교사 — 12-15 공고)
--    새 규칙(superseded_editions)으로 라이브 62건을 대조했을 때 같이 잡힌 중복이다 —
--    재안내 공고 pen_job:1186910(같은 과목·같은 마감 2026-12-20)이 공개돼 있다. ②와 같이 내린다.
--
--    코드 수정(ai_refine.superseded_editions)이 다음부터 자동으로 한다.
--
-- ※ content_hash·guide 는 건드리지 않는다 — 다음 수집이 이 글을 다시 읽으면 날짜 기준으로
--    새 content_hash 를 저장한다(그때 AI 해설이 한 번 더 정리될 수 있다).

begin;

-- ① 장평중 연도 오기 → 2026년으로
update public.edu_programs
   set apply_start = '2026-12-18',
       apply_end   = '2026-12-22',
       deadline    = case when deadline = '2027-12-22' then '2026-12-22' else deadline end,
       status      = case when status = 'expired' then 'published' else status end
 where id = 'pen_job:1186897'
   and apply_end = '2027-12-22';

-- ② 상당중 옛 공고 내리기 (수정 공고 1186907 이 공개돼 있을 때만)
update public.edu_programs p
   set status = 'expired'
 where p.id = 'pen_job:1186789'
   and p.status = 'published'
   and exists (
     select 1
       from public.edu_programs n
      where n.id = 'pen_job:1186907'
        and n.status = 'published'
   );

-- ③ 성모여고 옛 공고 내리기 (재안내 1186910 이 공개돼 있을 때만)
update public.edu_programs p
   set status = 'expired'
 where p.id = 'pen_job:1186664'
   and p.status = 'published'
   and exists (
     select 1
       from public.edu_programs n
      where n.id = 'pen_job:1186910'
        and n.status = 'published'
   );

-- 확인: 기대 — 1186897 2026-12-18 ~ 2026-12-22 · published / 1186789·1186664 expired / 1186907·1186910 published
select id, status, apply_start, apply_end, deadline
  from public.edu_programs
 where id in ('pen_job:1186897', 'pen_job:1186789', 'pen_job:1186907', 'pen_job:1186664', 'pen_job:1186910')
 order by id;

commit;
