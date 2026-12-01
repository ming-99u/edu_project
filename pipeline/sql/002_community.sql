-- 교원모아 게시판 — 후기·꿀팁 / 건의·제보
--
--   001_edu_schema.sql 을 먼저 실행한 뒤 이 파일을 실행한다 (멱등).
--
--   읽기: 화면은 서버 API(/api/community/*)가 service_role 로 읽어 내려 준다.
--         그래서 테이블에는 정책을 두지 않는다 — anon 키로 직접 읽으면 0행이다.
--         (건의·제보 본문은 작성자·관리자만 보이므로, 가리는 판단은 서버가 한다)
--   쓰기: service_role 만. 회원 확인·분류 검증은 서버(lib/community-rules.ts)가 한다.

create extension if not exists pgcrypto;

CREATE TABLE IF NOT EXISTS edu_community_posts (
  id            uuid primary key default gen_random_uuid(),
  program_id    TEXT REFERENCES edu_programs(id) ON DELETE SET NULL,
  program_name  text,
  program_slug  text,
  member_id     uuid not null references public.edu_members (id) on delete cascade,
  author_label  text,
  category      text not null default 'review' CHECK (category IN ('review', 'question', 'suggestion')),
  title         text not null,
  content       text not null,
  tip_outcome   text,
  tip_duration  text,
  tip_docs      text,
  comment_count integer not null default 0,
  is_hidden     boolean not null default false,
  source_type   text not null default 'member',
  created_at    timestamptz not null default now(),
  updated_at    timestamptz
);
create index if not exists edu_community_posts_list_idx on edu_community_posts (is_hidden, category, created_at desc);
create index if not exists edu_community_posts_program_idx on edu_community_posts (program_id);
create index if not exists edu_community_posts_member_idx on edu_community_posts (member_id);

ALTER TABLE edu_community_posts ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS edu_community_comments (
  id           uuid primary key default gen_random_uuid(),
  post_id      uuid not null references edu_community_posts (id) on delete cascade,
  parent_id    uuid references edu_community_comments (id) on delete cascade,
  member_id    uuid not null references public.edu_members (id) on delete cascade,
  author_label text,
  content      text not null,
  is_hidden    boolean not null default false,
  created_at   timestamptz not null default now()
);
create index if not exists edu_community_comments_post_idx on edu_community_comments (post_id, created_at);

ALTER TABLE edu_community_comments ENABLE ROW LEVEL SECURITY;

-- 댓글 수 캐시 — 글·댓글의 추가/삭제가 service_role 로 일어나므로 트리거로 맞춘다
create or replace function public.edu_bump_comment_count()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if tg_op = 'INSERT' then
    update edu_community_posts set comment_count = comment_count + 1 where id = new.post_id;
  elsif tg_op = 'DELETE' then
    update edu_community_posts set comment_count = greatest(comment_count - 1, 0) where id = old.post_id;
  end if;
  return null;
end
$$;

drop trigger if exists edu_community_comments_count on edu_community_comments;
create trigger edu_community_comments_count
  after insert or delete on edu_community_comments
  for each row execute function public.edu_bump_comment_count();
