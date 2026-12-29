-- 2026-12-29 — 교원모아 데이터 보정 (멱등 · 운영자가 실행)
--
-- ① gne_job:20261228090916163 (경상남도교육청 교육공무직원 1차 필기시험 합격자 발표 및 2차 면접시험 시행계획)
--    마감일이 면접일(2027-01-09)로 오추출됐다.
--    · 실제 서류(경력증명서) 제출 마감은 2027-01-04 16:00 — 게시판 본문 "- … 대상자는 2027. 1. 4.(월) 16:00까지 경력증명서를 제출",
--      첨부 공고문 "※ 마감일(2027. 1. 4.) 16:00까지 전자우편 도착분에 한함".
--    · 원인: 게시판 본문 첫 '…까지'가 "1. 면접시험 일시: 2027. 1. 9.(토) 08:30까지 입실 완료"(면접 입실 시각)였다.
--      코드(normalize.parse_deadline 일정 문맥 제외 + pipeline guide.deadline 우선)를 같은 PR 에서 고친다.
--    · apply_start·apply_end 는 둘 다 비어 있어 건드리지 않는다(신청 기간이 있는 공고가 아니다).
--
-- ② 같은 글의 글 유형(guide.doc_type)이 material(자료형)로 분류됐다 — 제목의 "…면접시험 시행계획"이
--    자료형 제목 낱말(시행\s*계획)에 걸렸다. 채용·시험 공고이므로 notice(공고형)로 바꾼다(제목 규칙도 PR 에서 고친다).
--    기대 결과: 상세 라벨 "지원 대상/신청 기간", /open D-6(2026-12-29 기준), JSON-LD validThrough 2027-01-04.
--
-- 실행: 머지·배포 뒤 Supabase 대시보드 → SQL Editor 에서 한 번 실행한다(멱등 — 이미 고쳐졌으면 0행).
--   피클은 DB 를 직접 고치지 않는다 — 운영자가 이 파일을 실행한다.

begin;

-- ① 마감일 2027-01-09 → 2027-01-04 (아직 옛 날짜일 때만)
update public.edu_programs
   set deadline = '2027-01-04'
 where id = 'gne_job:20261228090916163'
   and deadline = '2027-01-09'
returning id, deadline, apply_start, apply_end;

-- ② guide.doc_type material → notice (아직 material 일 때만)
update public.edu_programs
   set guide = jsonb_set(guide, '{doc_type}', '"notice"'::jsonb)
 where id = 'gne_job:20261228090916163'
   and guide->>'doc_type' = 'material'
returning id, guide->>'doc_type' as doc_type;

-- 확인 — 마감일 2027-01-04 · doc_type notice · apply_end 는 비어 있어야 한다
select id, name, deadline, apply_start, apply_end, guide->>'doc_type' as doc_type
  from public.edu_programs
 where id = 'gne_job:20261228090916163';

commit;
