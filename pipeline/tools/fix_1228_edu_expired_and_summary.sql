-- 2026-12-28 — 교원모아 데이터 보정 (멱등 · 운영자가 실행)
--
-- ① 마감 13일 지난 채용 공고 2건 내림(status=expired)
--    · pen_job:1185998  부산유아교육진흥원 유아놀이상담사 6명 — 요약 "원서는 12월 15일 17시까지"
--    · pen_job:1185957  동림학원 기간제교사 14명 — 요약 "원서는 12월 15일 12시까지"
--    둘 다 12-10 수집 행(게시판 최신 10건 밖이라 다시 수집되지 않음)이라 deadline 이 빈 채 남아
--    /open "기간 확인 11건" 에 들어갔다. 지금 파서(parse_application_period)로 두 요약을 읽으면 둘 다
--    2026-12-15 가 나온다(신청 시작일은 요약에 없다 — apply_start 는 채우지 않는다).
--    ※ content_hash·guide·deleted_at 은 건드리지 않는다 — 상세 주소는 그대로 열리고 '마감' 안내만 붙는다.
--
-- ② goegn_help:1358668(경기도교육감 소속 교육공무직원 복무제도 안내) 빈 요약 채우기
--    /api/programs 66건 중 유일하게 `요약` 이 빈 공개 글이었다(AI 가 guide 만 쓰고 summary 를 null 로 둠).
--    guide.attachment_summary(이미 화면 "첨부 핵심 요약"에 쓰는 문장)에서 그대로 파생한다 — 새 사실 없음.
--    코드: normalize.summary_from_guide + ai_refine.apply 공개 전 빈 요약 가드(같은 PR).
--    기대 결과(224자): "경기도교육청 노사협력과가 2025. 12. 30. 펴낸 교육공무직원(특수운영직군 포함)
--    복무제도 안내다. 복무 관리 개요, 근로일·근로시간, 출장·교육, 휴일, 휴가(연차·특별휴가·병가·공가),
--    휴직, 모성보호, 일·가정 양립 지원, 특수운영직군 복무, 각종 서식 순으로 구성된다. NEIS 근무상황
--    신청 방법과 분류, 병가 진단서 제출 기준, 휴직 유형별 연차·근속 인정 여부까지 표로 정리돼 있다."
--
-- ③ doc_kind 제목 규칙 보강(안내·합의서·회의결과·운영방안)에 맞춰 기존 5건 guide.doc_type 을 material 로
--    · /open 은 제목만 보는 docKind(row.name) 로 바로 "지침·자료" 로 옮겨지지만, 상세는 저장된
--      guide.doc_type 을 먼저 믿으므로(web/lib/doc-type.ts docKind) 저장값도 맞춘다.
--    · ice_labor:3363913(교섭·협의 합의서) · cbe_labor:1577436(생활임금위원회 회의결과)
--      · goegn_help:1413769(채용 사전심사제 운영방안) · goegn_help:1358668(복무제도 안내)
--      · gew_welfare:1200264(맞춤형복지 단체보험 청구 안내)
--
-- 실행: 머지·배포 뒤 Supabase 대시보드 → SQL Editor 에서 한 번 실행한다(멱등 — 이미 고쳐졌으면 0행).
--   피클은 DB 를 직접 고치지 않는다 — 운영자가 이 파일을 실행한다.

begin;

-- ① 마감 지난 채용 2건
update public.edu_programs
   set apply_end = '2026-12-15',
       deadline  = '2026-12-15',
       status    = 'expired'
 where id in ('pen_job:1185998', 'pen_job:1185957')
   and (apply_end is distinct from '2026-12-15'
        or deadline is distinct from '2026-12-15'
        or status is distinct from 'expired')
returning id, apply_end, deadline, status;

-- ② goegn_help:1358668 빈 요약 — guide.attachment_summary 에서 파생
update public.edu_programs
   set summary = left(btrim(guide->>'attachment_summary'), 300)
 where id = 'goegn_help:1358668'
   and coalesce(summary, '') = ''
   and length(coalesce(guide->>'attachment_summary', '')) >= 20
returning id, length(summary) as summary_len, left(summary, 60) as summary_head;

-- ③ 자료형 표시 정합 — 제목 규칙 보강으로 자료형이 된 5건
update public.edu_programs
   set guide = jsonb_set(guide, '{doc_type}', '"material"'::jsonb)
 where id in (
         'ice_labor:3363913',
         'cbe_labor:1577436',
         'goegn_help:1413769',
         'goegn_help:1358668',
         'gew_welfare:1200264'
       )
   and coalesce(guide->>'doc_type', '') = 'notice'
returning id, guide->>'doc_type' as doc_type;

-- 확인 ① — 두 글이 expired 이고 유효기간이 2026-12-15 로 맞는지
select id, name, apply_start, apply_end, deadline, status
  from public.edu_programs
 where id in ('pen_job:1185998', 'pen_job:1185957')
 order by id;

-- 확인 ② — 요약이 빈 공개 글이 0건인지 (0행이어야 한다)
select id, name
  from public.edu_programs
 where status = 'published'
   and deleted_at is null
   and coalesce(btrim(summary), '') = '';

-- 확인 ③ — 5건의 guide.doc_type
select id, guide->>'doc_type' as doc_type, name
  from public.edu_programs
 where id in (
         'ice_labor:3363913',
         'cbe_labor:1577436',
         'goegn_help:1413769',
         'goegn_help:1358668',
         'gew_welfare:1200264'
       )
 order by id;

commit;
