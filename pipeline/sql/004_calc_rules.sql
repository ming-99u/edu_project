-- 교원모아 — 맞춤형복지 계산기 기준값 (edu_calc_rules)
--
--   001~003 을 먼저 실행한 뒤 이 파일을 실행한다 (멱등).
--
-- 무엇을 담나
--   edu_calc_rules — 계산기(web/lib/calc-welfare.ts)가 쓰는 교육청별 배정 점수 1벌 = 1행.
--     · kind   : 지금은 'welfare'(맞춤형복지 점수) 하나. 나중에 연가·육아시간도 같은 표에 담을 수 있다.
--     · code   : 교육청 코드 — lib/regions.ts 의 시도 표기('서울', '경기', … '제주')
--     · payload: Web 의 WelfareOffice 와 같은 모양(부분 허용). 없는 칸은 코드 기본값을 그대로 쓴다.
--                { base, seniority{flatYears,flat,perYearAfter,max},
--                  family{spouse,ascendant,child1,child2,child3plus,maxDependents},
--                  extra{newHire,lowCareer{1..5},health}, year, verified,
--                  basis{label,url}, note }
--     · status : 'applied' = 화면이 읽는 값 / 'pending' = 파이프라인이 뽑았지만 사람이 확인해야 하는 후보
--     · verified: 지침 원문에서 값을 확인했으면 true (파이프라인이 원문에서 뽑았으면 true)
--     · source_*: 어느 글의 어떤 지침에서 뽑았는지(나중에 근거를 확인할 수 있게)
--
-- 왜 status 를 나누나
--   계산기는 교직원이 자기 복지점수를 가늠하는 화면이다. 지침에서 절반만 뽑았거나 교육공무직 전용
--   지침(기본 650점 등)인 값을 공무원·교원 값으로 조용히 덮으면 계산기가 틀린 답을 자신 있게 보여 준다.
--   그래서 파이프라인은 **한 교육청 값을 통째로 뽑고 새 연도일 때만** 'applied' 로 쓰고,
--   그 밖은 'pending' 으로 남겨 사람이 확인하게 한다. 화면은 'applied' 만 읽는다.
--
-- 안전성
--   · 이 파일을 실행하지 않아도 사이트는 그대로 돈다 — lib/calc-rules.ts 가 "표 없음"을 코드 기본값으로 읽는다.
--   · 멱등: if not exists / or replace — 다시 실행해도 무해.

-- pgcrypto 불필요 — 이 표는 uuid 를 만들지 않고 (kind, code, status) 복합 키를 쓴다.

create table if not exists public.edu_calc_rules (
  kind              text not null default 'welfare',
  code              text not null,
  status            text not null default 'applied' check (status in ('applied', 'pending')),
  payload           jsonb not null default '{}'::jsonb,
  year              integer,
  verified          boolean not null default false,
  source_program_id text,
  source_label      text,
  source_url        text,
  updated_by        text,
  updated_at        timestamptz not null default now(),
  primary key (kind, code, status)
);

create index if not exists edu_calc_rules_status_idx on public.edu_calc_rules (status, kind);

alter table public.edu_calc_rules enable row level security;
-- 정책을 두지 않는다 → service_role 만 직접 읽고 쓴다. 공개는 아래 view 로만.

-- ── 공개 view: 화면에 필요한 칸만 ────────────────────────────────
create or replace view public.edu_calc_rules_public as
select kind, code, payload, year, verified, source_label, updated_at
  from public.edu_calc_rules
 where status = 'applied';

revoke all on public.edu_calc_rules_public from public;
grant select on public.edu_calc_rules_public to anon, authenticated;

-- ── RPC: 계산기 기준값 1벌 멱등 적재 ────────────────────────────
--   payload: { kind, code, status, payload, year, verified,
--              source_program_id, source_label, source_url, updated_by }
--   반환: 'inserted' | 'updated' | 'unchanged' | 'missing'
create or replace function public.edu_upsert_calc_rule(payload jsonb)
returns text
language plpgsql
security definer
set search_path = public
as $$
declare
  -- 파라미터 이름(payload)이 표의 열 이름과 같아 UPDATE 안에서 모호해진다(42702).
  -- 지역 변수로 한 번 복사해 두고 그것만 쓴다.
  v_in       jsonb := payload;
  v_kind     text := coalesce(nullif(payload->>'kind', ''), 'welfare');
  v_code     text := nullif(payload->>'code', '');
  v_status   text := coalesce(nullif(payload->>'status', ''), 'applied');
  v_payload  jsonb := coalesce(payload->'payload', '{}'::jsonb);
  v_year     integer := nullif(payload->>'year', '')::integer;
  v_verified boolean := coalesce((payload->>'verified')::boolean, false);
  v_existing public.edu_calc_rules;
begin
  if v_code is null then
    return 'missing';
  end if;
  if v_status not in ('applied', 'pending') then
    raise exception 'edu_upsert_calc_rule: status 는 applied|pending 이어야 합니다 (받은 값: %)', v_status;
  end if;
  if v_payload = '{}'::jsonb then
    return 'missing';
  end if;

  select * into v_existing
    from public.edu_calc_rules t
   where t.kind = v_kind and t.code = v_code and t.status = v_status;

  if found then
    -- 같은 값으로 다시 돌았으면 아무것도 쓰지 않는다 (매일 도는 파이프라인)
    if v_existing.payload = v_payload
       and v_existing.year is not distinct from v_year
       and v_existing.verified = v_verified
       and coalesce(v_existing.source_program_id, '') = coalesce(nullif(v_in->>'source_program_id', ''), '')
    then
      return 'unchanged';
    end if;
    update public.edu_calc_rules t set
      payload           = v_payload,
      year              = v_year,
      verified          = v_verified,
      source_program_id = coalesce(nullif(v_in->>'source_program_id', ''), t.source_program_id),
      source_label      = coalesce(nullif(v_in->>'source_label', ''), t.source_label),
      source_url        = coalesce(nullif(v_in->>'source_url', ''), t.source_url),
      updated_by        = coalesce(nullif(v_in->>'updated_by', ''), t.updated_by),
      updated_at        = now()
    where t.kind = v_kind and t.code = v_code and t.status = v_status;
    return 'updated';
  end if;

  insert into public.edu_calc_rules (
    kind, code, status, payload, year, verified,
    source_program_id, source_label, source_url, updated_by, updated_at
  ) values (
    v_kind, v_code, v_status, v_payload, v_year, v_verified,
    nullif(v_in->>'source_program_id', ''),
    nullif(v_in->>'source_label', ''),
    nullif(v_in->>'source_url', ''),
    nullif(v_in->>'updated_by', ''),
    now()
  );
  return 'inserted';
end
$$;

revoke all on function public.edu_upsert_calc_rule(jsonb) from public, anon, authenticated;
grant execute on function public.edu_upsert_calc_rule(jsonb) to service_role;

-- ── 운영자 화면용: 지금 어떤 계산기 기준값이 적용돼 있는지 ─────────────
create or replace function public.edu_calc_rule_stats()
returns table (code text, year integer, verified boolean, rule_status text, updated_at timestamptz)
language sql
stable
security definer
set search_path = public
as $$
  select r.code, r.year, r.verified, r.status, r.updated_at
    from public.edu_calc_rules r
   order by r.status, r.code
$$;

revoke all on function public.edu_calc_rule_stats() from public, anon, authenticated;
grant execute on function public.edu_calc_rule_stats() to service_role;
