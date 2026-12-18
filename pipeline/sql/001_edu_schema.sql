-- 교원모아(edu_project) Supabase 스키마
--
--   복지모아(gov_project)·비즈모아(biz_project)와 **같은 Supabase 프로젝트**를 쓴다.
--   규칙: 이 사이트의 모든 테이블·인덱스·함수·뷰는 `edu_` 로 시작한다.
--         복지모아의 기존 테이블(programs, members, community_posts, refine_rules …)과 비즈모아의 biz_ 테이블은
--         이 파일에서 만들지도, 고치지도, 지우지도 않는다 — 격리가 전제다.
--
--   Supabase 대시보드 → SQL Editor 에 이 파일을 붙여 실행한다 (멱등 — 여러 번 실행해도 된다).
--   이어서 002_community.sql 을 실행한다.
--
-- 설계
--   * edu_programs       : 수집한 교육청 게시글 1건 = 1행. id 는 "source:게시글번호" (pipeline models.py)
--   * edu_members        : 회원(이메일·소셜). 개인정보 칸은 lib/pii.ts 가 암호문 칸도 함께 쓴다
--   * edu_bookmarks      : 찜
--   * edu_refine_rules   : 운영자가 고치는 2차 가공 규칙(버전 이력)
--   * edu_program_changes: 원문 변경 이력 — 상세 페이지가 읽는다
--   * edu_program_staging·edu_sync_state : 수집 진행·동기화 상태(운영자 화면)
--   * edu_blog_posts     : (선택) 외부 블로그 발행 기록
--
--   RLS
--     - edu_programs·edu_blog_posts·edu_program_changes 는 공개 읽기 정책만 둔다 (anon 키로 읽기).
--     - 회원·찜·규칙·상태 테이블은 RLS 만 켜고 정책을 두지 않는다 → service_role 만 접근(서버 API).
--       그래서 개인정보·운영 데이터가 브라우저 anon 키로 새지 않는다.
--
--   RPC
--     - edu_upsert_program(payload jsonb) → 'inserted' | 'updated' | 'unchanged'
--       ('unchanged' = 본문 지문이 같음. 그래도 첨부·기간·분류처럼 파싱으로 정정되는 칸은 새 값이
--        있을 때만 맞춘다 — 값이 없으면 기존 값을 지우지 않는다)
--     - edu_apply_refined(payload jsonb)  → 'applied' | 'stale' | 'missing'
--     - edu_program_stats()                   → (category, region, cnt) 공개 글 집계
--     - edu_refine_queue (view)           → 2차 가공 대기 글

create extension if not exists pgcrypto;

-- ── 1. edu_programs ─────────────────────────────────────────────
create table if not exists public.edu_programs (
  id                 text primary key,
  slug               text unique,
  source             text not null,
  source_id          text not null,
  name               text not null,
  url                text,
  category           text,
  subcategory        text,
  region             text default '전국',
  district           text,
  provider_name      text,
  managing_agency    text,
  contact            text,
  target             text,
  amount             text,
  benefit_type       text,
  summary            text,
  apply_method       text,
  apply_start        text,
  apply_end          text,
  deadline           text,
  status             text not null default 'published',
  views              integer not null default 0,
  author             text,
  posted_at          text,
  hashtags           text[] not null default '{}',
  attachments        jsonb not null default '[]'::jsonb,
  attachment_text    text,
  attachment_meta    jsonb not null default '[]'::jsonb,
  attachment_hash    text,
  attachment_summary text,
  content_hash       text,
  content_html       text,
  guide              jsonb,
  documents          text[] not null default '{}',
  pitfalls           jsonb not null default '[]'::jsonb,
  year_changes       jsonb,
  self_check_items   jsonb,
  checklist_docs     jsonb,
  -- 자격 요건(향후 맞춤 안내용) — 지금은 비워 둔다
  elig_age_min       integer,
  elig_age_max       integer,
  elig_income_max    numeric,
  elig_household_min integer,
  elig_household_max integer,
  elig_regions       text[],
  elig_requires      text[],
  elig_excludes      text[],
  elig_needs_check   text[],
  elig_confidence    text,
  elig_basis         text,
  collected_at       text,
  source_updated_at  text,
  registered_at      text,
  updated_at         text,
  refined_at         timestamptz,
  created_at         timestamptz not null default now(),
  deleted_at         timestamptz
);

create index if not exists edu_programs_status_created_idx on public.edu_programs (status, created_at desc);
create index if not exists edu_programs_category_idx on public.edu_programs (category);
create index if not exists edu_programs_region_idx on public.edu_programs (region);
create index if not exists edu_programs_slug_idx on public.edu_programs (slug);
create unique index if not exists edu_programs_source_source_id_idx on public.edu_programs (source, source_id);

alter table public.edu_programs enable row level security;
drop policy if exists "edu_programs public read" on public.edu_programs;
create policy "edu_programs public read" on public.edu_programs
  for select to anon, authenticated
  using (status in ('published', 'draft'));

-- ── 2. edu_members ──────────────────────────────────────────────
create table if not exists public.edu_members (
  id                  uuid primary key default gen_random_uuid(),
  email               text unique,
  name                text,
  phone               text,
  password_hash       text,
  active              boolean default true,
  social_provider     text default 'email',
  social_id           text,
  email_notify        boolean default false,
  sms_notify          boolean default false,
  is_admin            boolean not null default false,
  email_enc           text,
  email_lookup        text,
  name_enc            text,
  phone_enc           text,
  agreed_at           timestamptz,
  marketing_agreed_at timestamptz,
  overseas_agreed_at  timestamptz,
  age_confirmed_at    timestamptz,
  last_login_at       date,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);
create index if not exists edu_members_email_lookup_idx on public.edu_members (email_lookup);
create index if not exists edu_members_social_idx on public.edu_members (social_provider, social_id);
alter table public.edu_members enable row level security;

-- ── 3. edu_bookmarks (찜) ───────────────────────────────────────
create table if not exists public.edu_bookmarks (
  member_id  uuid not null references public.edu_members (id) on delete cascade,
  program_id text not null references public.edu_programs (id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (member_id, program_id)
);
create index if not exists edu_bookmarks_program_idx on public.edu_bookmarks (program_id);
alter table public.edu_bookmarks enable row level security;

-- ── 4. edu_refine_rules (운영자 규칙 버전) ───────────────────────
create table if not exists public.edu_refine_rules (
  id         bigserial primary key,
  body       text not null,
  version    text not null,
  note       text,
  is_current boolean not null default false,
  created_by text,
  created_at timestamptz not null default now()
);
create unique index if not exists edu_refine_rules_current_idx on public.edu_refine_rules (is_current) where is_current;
alter table public.edu_refine_rules enable row level security;

insert into public.edu_refine_rules (body, version, note, is_current, created_by)
select '# 교원모아 2차 가공 규칙

- 원문에 없는 값은 만들지 않는다. 못 뽑은 칸은 비운다.
- 요약은 교직원이 바로 판단할 수 있는 말로 2문장 이내.
- 기간·금액·대상은 원문 표기를 그대로 쓰고, 계산해서 바꾸지 않는다.
- 첨부 서식 이름은 원문 파일명 그대로 (다운로드 링크는 guide.forms).
- 함정 문구는 80자 이내로 쓴다 (기한·금액이 문장 끝에서 잘리지 않게 한 문장으로).', '1', '초기 규칙', true, 'system'
where not exists (select 1 from public.edu_refine_rules);

-- ── 5. edu_program_changes (원문 변경 이력) ─────────────────────
create table if not exists public.edu_program_changes (
  id         bigserial primary key,
  program_id text not null references public.edu_programs (id) on delete cascade,
  field      text not null,
  before     text,
  after      text,
  changed_at timestamptz not null default now()
);
create index if not exists edu_program_changes_program_idx on public.edu_program_changes (program_id, changed_at desc);
alter table public.edu_program_changes enable row level security;
drop policy if exists "edu_program_changes public read" on public.edu_program_changes;
create policy "edu_program_changes public read" on public.edu_program_changes
  for select to anon, authenticated using (true);

-- ── 6. edu_blog_posts (선택 — 외부 블로그 발행 기록) ─────────────
create table if not exists public.edu_blog_posts (
  id               uuid primary key default gen_random_uuid(),
  title            text,
  slug             text unique,
  content_html     text,
  meta_description text,
  category         text,
  amount           text,
  target           text,
  url              text,
  status           text default 'draft',
  blogger_url      text,
  program_id       text references public.edu_programs (id) on delete set null,
  published_at     timestamptz,
  created_at       timestamptz not null default now()
);
alter table public.edu_blog_posts enable row level security;
drop policy if exists "edu_blog_posts public read" on public.edu_blog_posts;
create policy "edu_blog_posts public read" on public.edu_blog_posts
  for select to anon, authenticated using (status = 'published');

-- ── 7. 운영자 화면이 읽는 상태 테이블 ───────────────────────
create table if not exists public.edu_program_staging (
  id         bigserial primary key,
  program_id text,
  source     text,
  stage      text,
  note       text,
  created_at timestamptz not null default now()
);
alter table public.edu_program_staging enable row level security;

create table if not exists public.edu_sync_state (
  source       text primary key,
  last_success timestamptz,
  last_error   text,
  updated_at   timestamptz not null default now()
);
alter table public.edu_sync_state enable row level security;

create table if not exists public.edu_user_profiles (
  member_id uuid primary key references public.edu_members (id) on delete cascade,
  region    text,
  created_at timestamptz not null default now()
);
alter table public.edu_user_profiles enable row level security;

create table if not exists public.edu_alert_settings (
  member_id  uuid primary key references public.edu_members (id) on delete cascade,
  email_on   boolean not null default false,
  created_at timestamptz not null default now()
);
alter table public.edu_alert_settings enable row level security;

create table if not exists public.edu_collect_runs (
  id          bigserial primary key,
  source      text,
  started_at  timestamptz not null default now(),
  finished_at timestamptz,
  inserted    integer default 0,
  updated     integer default 0,
  unchanged   integer default 0,
  errors      integer default 0,
  note        text
);
alter table public.edu_collect_runs enable row level security;

-- ── 8. RPC: 수집 결과 멱등 적재 ─────────────────────────────
create or replace function public.edu_upsert_program(payload jsonb)
returns text
language plpgsql
security definer
set search_path = public
as $$
declare
  v_id      text := nullif(payload->>'id', '');
  v_hash    text := coalesce(payload->>'content_hash', '');
  v_existing public.edu_programs;
begin
  if v_id is null then
    raise exception 'edu_upsert_program: id 가 없습니다';
  end if;

  select * into v_existing from public.edu_programs where id = v_id;

  if found then
    if coalesce(v_existing.content_hash, '') = v_hash and v_hash <> '' then
      -- 본문이 같아도 첨부를 새로 읽었을 수 있다(예전엔 views·updated_at 만 갱신해 첨부가 영영 비었다).
      -- 또 본문 글자는 그대로인데 파서·분류 규칙만 고쳐 기간·분류가 달라지는 일이 있다
      -- (2026-12-09 금성고 기간제교사·시설관리실무사 두 건은 분야 키워드를 고쳤는데도 지문이 같아
      --  옛 분야에 남았다 — 파이프라인이 patch_program 으로 한 칸씩 정정하던 자리).
      -- 그래서 파싱으로 정정될 수 있는 칸도 여기서 함께 맞춘다 (2026-12-10).
      -- 새 값이 비어 있으면(NULL·'') 기존 값을 지우지 않는다 — 본문이 그대로인데 못 읽은 값으로
      -- 덮으면 화면이 빈다. 값이 있는데 다를 때만 바뀐다.
      -- amount·target·attachment_summary 는 2차 가공(AI·규칙 해설)이 쓰는 칸이라 여기서 건드리지 않는다.
      update public.edu_programs
         set views = greatest(coalesce(views, 0), coalesce((payload->>'views')::int, 0)),
             updated_at = coalesce(nullif(payload->>'updated_at', ''), updated_at),
             category = coalesce(nullif(payload->>'category', ''), category),
             region = coalesce(nullif(payload->>'region', ''), region),
             apply_method = coalesce(nullif(payload->>'apply_method', ''), apply_method),
             apply_start = coalesce(nullif(payload->>'apply_start', ''), apply_start),
             apply_end = coalesce(nullif(payload->>'apply_end', ''), apply_end),
             deadline = coalesce(nullif(payload->>'deadline', ''), deadline),
             provider_name = coalesce(nullif(payload->>'provider_name', ''), provider_name),
             managing_agency = coalesce(nullif(payload->>'managing_agency', ''), managing_agency),
             contact = coalesce(nullif(payload->>'contact', ''), contact),
             author = coalesce(nullif(payload->>'author', ''), author),
             posted_at = coalesce(nullif(payload->>'posted_at', ''), posted_at),
             hashtags = coalesce((select array_agg(value) from jsonb_array_elements_text(payload->'hashtags') as t(value)), hashtags),
             attachments = case
                             when jsonb_typeof(payload->'attachments') = 'array'
                              and jsonb_array_length(payload->'attachments') > 0
                             then payload->'attachments'
                             else attachments
                           end,
             attachment_meta = case
                             when jsonb_typeof(payload->'attachment_meta') = 'array'
                              and jsonb_array_length(payload->'attachment_meta') > 0
                             then payload->'attachment_meta'
                             else attachment_meta
                           end,
             attachment_text = coalesce(nullif(payload->>'attachment_text', ''), attachment_text),
             attachment_hash = coalesce(nullif(payload->>'attachment_hash', ''), attachment_hash),
             -- 본문형 공고의 게시판 본문·표식 (2026-12-14) — 칸은 005_program_body_extra.sql 이 만든다.
             -- 칸이 아직 없는 DB 에서는 이 함수도 예전 판이므로 여기까지 오지 않는다.
             body_text = coalesce(nullif(payload->>'body_text', ''), body_text),
             extra = case
                       when jsonb_typeof(payload->'extra') = 'object' then payload->'extra'
                       else extra
                     end
       where id = v_id;
      return 'unchanged';
    end if;

    update public.edu_programs set
      slug               = coalesce(nullif(payload->>'slug', ''), slug),
      source             = coalesce(nullif(payload->>'source', ''), source),
      source_id          = coalesce(nullif(payload->>'source_id', ''), source_id),
      name               = coalesce(nullif(payload->>'name', ''), name),
      url                = coalesce(nullif(payload->>'url', ''), url),
      category           = coalesce(nullif(payload->>'category', ''), category),
      region             = coalesce(nullif(payload->>'region', ''), region),
      provider_name      = coalesce(nullif(payload->>'provider_name', ''), provider_name),
      managing_agency    = coalesce(nullif(payload->>'managing_agency', ''), managing_agency),
      contact            = coalesce(nullif(payload->>'contact', ''), contact),
      target             = coalesce(nullif(payload->>'target', ''), target),
      amount             = coalesce(nullif(payload->>'amount', ''), amount),
      summary            = coalesce(nullif(payload->>'summary', ''), summary),
      apply_method       = coalesce(nullif(payload->>'apply_method', ''), apply_method),
      apply_start        = nullif(payload->>'apply_start', ''),
      apply_end          = nullif(payload->>'apply_end', ''),
      deadline           = nullif(payload->>'deadline', ''),
      status             = coalesce(nullif(payload->>'status', ''), status),
      views              = greatest(coalesce(views, 0), coalesce((payload->>'views')::int, 0)),
      author             = coalesce(nullif(payload->>'author', ''), author),
      posted_at          = coalesce(nullif(payload->>'posted_at', ''), posted_at),
      hashtags           = coalesce((select array_agg(value) from jsonb_array_elements_text(payload->'hashtags') as t(value)), hashtags),
      -- 빈 배열([])을 보낸 글은 "첨부 없음"이 아니라 "이번에 못 읽음"이다. 기존 첨부를 지우지 않는다.
      -- (예전에는 coalesce 가 [] 를 그대로 받아, 첨부를 못 읽은 채 다시 올린 글의 첨부가 사라졌다 — 2026-12-02)
      attachments        = case
                             when jsonb_typeof(payload->'attachments') = 'array'
                              and jsonb_array_length(payload->'attachments') > 0
                             then payload->'attachments'
                             else attachments
                           end,
      attachment_text    = coalesce(nullif(payload->>'attachment_text', ''), attachment_text),
      attachment_meta    = case
                             when jsonb_typeof(payload->'attachment_meta') = 'array'
                              and jsonb_array_length(payload->'attachment_meta') > 0
                             then payload->'attachment_meta'
                             else attachment_meta
                           end,
      attachment_hash    = coalesce(nullif(payload->>'attachment_hash', ''), attachment_hash),
      content_hash       = coalesce(nullif(payload->>'content_hash', ''), content_hash),
      content_html       = coalesce(nullif(payload->>'content_html', ''), content_html),
      collected_at       = coalesce(nullif(payload->>'collected_at', ''), collected_at),
      source_updated_at  = coalesce(nullif(payload->>'source_updated_at', ''), source_updated_at),
      registered_at      = coalesce(nullif(payload->>'registered_at', ''), registered_at),
      body_text          = coalesce(nullif(payload->>'body_text', ''), body_text),
      extra              = case
                             when jsonb_typeof(payload->'extra') = 'object' then payload->'extra'
                             else extra
                           end,
      updated_at         = coalesce(nullif(payload->>'updated_at', ''), updated_at)
    where id = v_id;
    return 'updated';
  end if;

  insert into public.edu_programs (
    id, slug, source, source_id, name, url, category, region, provider_name, managing_agency,
    contact, target, amount, summary, apply_method, apply_start, apply_end, deadline, status,
    views, author, posted_at, hashtags, attachments, attachment_text, attachment_meta,
    attachment_hash, content_hash, content_html, collected_at, source_updated_at, registered_at, updated_at,
    body_text, extra
  ) values (
    v_id,
    coalesce(nullif(payload->>'slug', ''), 'edu-' || v_id),
    coalesce(nullif(payload->>'source', ''), 'unknown'),
    coalesce(nullif(payload->>'source_id', ''), v_id),
    coalesce(nullif(payload->>'name', ''), '(제목 없음)'),
    nullif(payload->>'url', ''),
    nullif(payload->>'category', ''),
    coalesce(nullif(payload->>'region', ''), '전국'),
    nullif(payload->>'provider_name', ''),
    nullif(payload->>'managing_agency', ''),
    nullif(payload->>'contact', ''),
    nullif(payload->>'target', ''),
    nullif(payload->>'amount', ''),
    nullif(payload->>'summary', ''),
    nullif(payload->>'apply_method', ''),
    nullif(payload->>'apply_start', ''),
    nullif(payload->>'apply_end', ''),
    nullif(payload->>'deadline', ''),
    coalesce(nullif(payload->>'status', ''), 'published'),
    coalesce((payload->>'views')::int, 0),
    nullif(payload->>'author', ''),
    nullif(payload->>'posted_at', ''),
    coalesce((select array_agg(value) from jsonb_array_elements_text(payload->'hashtags') as t(value)), '{}'),
    coalesce(payload->'attachments', '[]'::jsonb),
    nullif(payload->>'attachment_text', ''),
    coalesce(payload->'attachment_meta', '[]'::jsonb),
    nullif(payload->>'attachment_hash', ''),
    nullif(payload->>'content_hash', ''),
    nullif(payload->>'content_html', ''),
    nullif(payload->>'collected_at', ''),
    nullif(payload->>'source_updated_at', ''),
    nullif(payload->>'registered_at', ''),
    nullif(payload->>'updated_at', ''),
    nullif(payload->>'body_text', ''),
    case when jsonb_typeof(payload->'extra') = 'object' then payload->'extra' else '{}'::jsonb end
  );
  return 'inserted';
end
$$;revoke all on function public.edu_upsert_program(jsonb) from public, anon, authenticated;
grant execute on function public.edu_upsert_program(jsonb) to service_role;

-- ── 9. RPC: 2차 가공 반영 ───────────────────────────────────
create or replace function public.edu_apply_refined(payload jsonb)
returns text
language plpgsql
security definer
set search_path = public
as $$
declare
  v_id   text := nullif(payload->>'id', '');
  v_row  public.edu_programs;
begin
  if v_id is null then
    return 'missing';
  end if;
  select * into v_row from public.edu_programs where id = v_id;
  if not found then
    return 'missing';
  end if;
  if coalesce(nullif(payload->>'content_hash', ''), '') <> coalesce(v_row.content_hash, '') then
    return 'stale';
  end if;

  update public.edu_programs set
    attachment_summary = coalesce(nullif(payload->>'attachment_summary', ''), attachment_summary),
    amount             = coalesce(nullif(payload->>'amount', ''), amount),
    target             = coalesce(nullif(payload->>'target', ''), target),
    documents          = coalesce((select array_agg(value) from jsonb_array_elements_text(payload->'documents') as t(value)), documents),
    pitfalls           = coalesce(payload->'pitfalls', pitfalls),
    guide              = coalesce(payload->'guide', guide),
    refined_at         = now()
  where id = v_id;
  return 'applied';
end
$$;

revoke all on function public.edu_apply_refined(jsonb) from public, anon, authenticated;
grant execute on function public.edu_apply_refined(jsonb) to service_role;

-- ── 10. 가공 대기열 view ────────────────────────────────────
create or replace view public.edu_refine_queue as
select *
  from public.edu_programs
 where status in ('published', 'draft')
   and (
     guide is null
     or coalesce(guide->>'attachment_hash', '') is distinct from coalesce(attachment_hash, '')
   )
 order by views desc, created_at desc
 limit 200;

-- 대기열은 첨부 전문이 들어 있다 — service_role 만 읽는다
revoke all on public.edu_refine_queue from public, anon, authenticated;
grant select on public.edu_refine_queue to service_role;

-- ── 11. 공개 집계 ───────────────────────────────────────────
create or replace function public.edu_program_stats()
returns table (category text, region text, cnt bigint)
language sql
stable
security definer
set search_path = public
as $$
  select p.category, p.region, count(*)::bigint
    from public.edu_programs p
   where p.status in ('published', 'draft')
   group by p.category, p.region;
$$;

revoke all on function public.edu_program_stats() from public;
grant execute on function public.edu_program_stats() to anon, authenticated;

-- ── 12. grants ──────────────────────────────────────────────
grant usage on schema public to anon, authenticated;
grant select on public.edu_programs, public.edu_blog_posts, public.edu_program_changes to anon, authenticated;
