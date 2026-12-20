-- 2026-12-20 — 교원모아 수집 소스 상태 (edu_source_status)
--
-- 왜: 인천 ice_labor 가 해외 러너에서 77바이트 메타 리프레시만 받고 0건 '성공'으로 넘어갔다.
--     전북 jbe_budget 은 14일 연속 실패했다. 화면(/admin)과 /api/stats 가 "어느 소스가
--     막혔는지·언제 마지막으로 성공했는지"를 볼 수 있게 수집 CLI 가 소스마다 한 줄을 upsert 한다.
--
-- 실행: 머지 뒤 Supabase 대시보드 → SQL Editor 에서 한 번 실행한다(멱등 — 여러 번 실행해도 된다).
--   표가 없어도 수집·화면은 멈추지 않는다: 파이프라인은 기록 실패를 삼키고, /admin·/api/stats 는 빈 목록으로 처리한다.
--   RLS 를 켜고 정책을 두지 않는다 → service_role(서버)만 읽고 쓴다.

create table if not exists public.edu_source_status (
  source               text primary key,
  -- ok | warn | blocked | failed
  status               text not null default 'ok',
  last_attempt         timestamptz,
  last_success         timestamptz,
  last_count           integer,
  consecutive_failures integer not null default 0,
  min_expected         integer,
  note                 text,
  updated_at           timestamptz not null default now()
);

alter table public.edu_source_status enable row level security;

-- 확인: 현재 기록된 소스 상태
select source, status, last_success, last_count, consecutive_failures, min_expected, note
  from public.edu_source_status
 order by source;
