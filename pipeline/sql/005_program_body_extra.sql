-- 005_program_body_extra.sql — 본문형 공고의 게시판 본문(body_text)·표식(extra) 칸 (2026-12-14 **초안**)
--
-- ## 실행하지 마세요 (피클은 DB 를 직접 고치지 않습니다)
-- 이 파일은 **제안 초안**입니다. 운영자가 검토한 뒤 Supabase SQL Editor 에서 한 번 실행합니다.
--
-- ## 왜 필요한가
--   · 교육청 게시판에는 본문 네 줄이 전부인 공고가 있다(초등 시간강사·기간제 채용 등). 첨부가 없다.
--   · 파이프라인은 그 본문을 `extra.body_text` 로 싣고(pipeline.program_to_row), AI 대기열은
--     `ai_refine._body_text()` 로 그 값을 원문으로 쓴다.
--   · 그런데 `edu_programs` 에 `extra`·`body_text` 칸이 없어 저장되지 않는다 → 대기열에서 본문이 빈 값이
--     되고, quality 가 `short` 로 떨어뜨려 그 글이 **매일 pending 에 갇힌다**(예: pen-job-1186295).
--   · `body_text` 칸도 함께 둔다 — 화면 본문(content_html)과 달리 **원문 글자**를 그대로 보관해
--     AI 가 다시 읽을 수 있게 한다.
--
-- ## 이 파일이 하는 일 (칸만 만든다)
--   1) `edu_programs.extra jsonb not null default '{}'` · `body_text text` 칸 추가
--   2) 두 칸의 설명(comment)
--   3) **기존 행**: extra 는 기본값 `{}` 로 채워지고 body_text 는 비어 있다. 지난 글의 본문은
--      다시 수집·가공되는 글부터 자연히 채워진다(파이프라인이 이미 payload 에 싣는다).
--      급하면 아래 '백필(선택)' 을 쓴다.
--
-- ## 함수는 001 에 있다 (한 곳에만 두는 저장소 관례 — tests/test_sql_upsert.py 가 지킨다)
--   `edu_upsert_program` 은 이 PR 에서 `pipeline/sql/001_edu_schema.sql` 안에서 두 칸을 저장하도록
--   고쳤다(칸이 없던 동안에는 RPC 가 모르는 키로 보고 버렸을 뿐 오류는 없었다).
--   001 은 `create table if not exists`·`create or replace function` 으로 쓰여 있어 **다시 돌려도 안전**하다.
--   실행 순서:
--     ① 이 파일(005) 로 칸을 만든다
--     ② 001 을 한 번 더 실행한다(함수만 새 판으로 바뀐다 — 표·자료는 그대로)
--     ③ 다음 파이프라인 실행에서 pen-job-1186295 가 `published` 로 올라오는지 본다
--
-- ## 백필(선택) — 화면 본문에서 글자만 뽑아 body_text 채우기
--   update public.edu_programs
--      set body_text = nullif(btrim(regexp_replace(regexp_replace(content_html, '<[^>]*>', ' ', 'g'), '\s+', ' ', 'g')), '')
--    where body_text is null
--      and content_html is not null
--      and length(regexp_replace(content_html, '<[^>]*>', '', 'g')) >= 100;
--   (HTML 엔티티(&amp; 등)는 그대로 남는다 — 급할 때만 쓰고, 정확한 값이 필요하면 재수집이 낫다)

alter table public.edu_programs
  add column if not exists body_text text,
  add column if not exists extra jsonb not null default '{}'::jsonb;

comment on column public.edu_programs.body_text is '게시판 본문 원문(첨부가 없는 본문형 공고) — AI 대기열이 원문으로 쓴다 (005)';
comment on column public.edu_programs.extra is '표식(제목 원본·본문형 여부 등) — 파이프라인이 싣는 값 (005)';
