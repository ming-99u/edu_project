-- 2026-12-27 — 교원모아 pen_job:1185851 분야·신청기간 교정 (금성고 2027 기간제교사 8명 채용)
--
-- 왜:
--   라이브 /api/programs 레코드가 카테고리 "제휴·생활" · 마감일 없음이었고,
--   /post/pen-job-1185851 은 브레드크럼 "홈 › 제휴·생활" · JSON-LD serviceType "제휴·생활 지원" ·
--   validThrough 없음이었다. 제목·요약은 "원서는 12월 11일 13시까지" 로 마감을 말한다(16일 지난 공고).
--   원인: 12-09 분류·기간 규칙을 고치기 전에 들어온 글이 게시판 최신 10건 밖으로 밀려 다시 수집되지 않아
--   저장 분야·기간이 낡았다. 지금 classify(제목)은 '기간제·공무직', 공고문 원문의
--   "1. 원서 접수 기간 - 2026.12.8.(화) ~ 2026.12.11.(금) 13시" 로 기간도 읽힌다.
--
-- 코드 수정(PR):
--   · normalize.py parse_application_period — "N월 N일 …까지" 꼴("원서는 12월 11일 13시까지")도 읽는다.
--   · pipeline.py reclassify_published — 공개 글 제목으로 classify() 를 다시 판정해 다르면 category 만 고친다.
--     apply-refined 뒤 매 실행마다 돈다(하루 1회, 공개 67행).
--   적용 뒤 다음 apply-refined 가 category '기간제·공무직' 을 자동으로 맞춘다. 아래 SQL 은 그 전에
--   화면·JSON-LD·/api/programs 를 바로 맞추는 용도다.
--
-- 실행: 머지·배포 뒤 Supabase 대시보드 → SQL Editor 에서 한 번 실행한다(멱등 — 이미 고쳐졌으면 0행).
--   피클은 DB 를 직접 고치지 않는다 — 운영자가 이 파일을 실행한다.
-- ※ content_hash·guide·deleted_at 은 건드리지 않는다.

begin;

update public.edu_programs
   set category    = '기간제·공무직',
       apply_start = '2026-12-08',
       apply_end   = '2026-12-11',
       deadline    = '2026-12-11',
       status      = 'expired'
 where id = 'pen_job:1185851'
   and (category is distinct from '기간제·공무직'
        or apply_start is distinct from '2026-12-08'
        or apply_end is distinct from '2026-12-11'
        or deadline is distinct from '2026-12-11'
        or status is distinct from 'expired')
returning id, category, apply_start, apply_end, deadline, status;

-- 확인용 (실행 뒤 눈으로 볼 때)
select id, category, apply_start, apply_end, deadline, status
  from public.edu_programs
 where id = 'pen_job:1185851';

commit;
