-- 2026-12-18 — 운영자 2차 가공 규칙(edu_refine_rules) 현재 버전에 '함정 80자' 한 줄 추가
--
--   실행: 머지 뒤 Supabase 대시보드 → SQL Editor 에서 한 번 실행한다(멱등).
--   지금 운영 규칙(v1, 172자)에는 길이 규칙이 없어, AI 가 쓴 함정 3건(1186747·1186770·1186781)이
--   화면의 80자 자르기에 걸렸다. 이미 80자 규칙이 본문에 있으면 아무것도 하지 않는다.
--   새 버전은 /admin/rules 저장과 같은 모양이다 — sha256 앞 8자리를 version 으로, 이전 버전은 is_current=false.
--   스위치(`- 키: 값`)가 아닌 줄은 refine.parse_rules 가 스위치로 읽지 않고, AI 2차 가공 지침 본문에만 쓰인다.
--
--   기대: version 이 새 8자리로 바뀌고 note = '12/18 — 함정 80자 규칙 추가', is_current 행 1개.

begin;

do $$
declare
  cur      public.edu_refine_rules%rowtype;
  added    text := '- 함정 문구는 80자 이내로 쓴다 (기한·금액이 문장 끝에서 잘리지 않게 한 문장으로).';
  new_body text;
begin
  select * into cur
    from public.edu_refine_rules
   where is_current
   limit 1;
  if cur.id is null then
    raise notice 'edu_refine_rules 에 현재 규칙이 없습니다 — 001_edu_schema.sql 을 먼저 실행하세요';
    return;
  end if;
  if position('80자' in cur.body) > 0 then
    raise notice '이미 80자 규칙이 있습니다 (version %) — 건너뜁니다', cur.version;
    return;
  end if;
  new_body := rtrim(cur.body) || E'\n' || added;
  update public.edu_refine_rules set is_current = false where is_current;
  insert into public.edu_refine_rules (body, version, note, is_current, created_by)
  values (
    new_body,
    substring(encode(digest(new_body, 'sha256'), 'hex') from 1 for 8),
    '12/18 — 함정 80자 규칙 추가',
    true,
    'sql:1218'
  );
end $$;

commit;

-- 확인용 — 지금 규칙 버전과 새 줄
select id, version, is_current, note, created_by, created_at,
       (position('80자' in body) > 0) as has_80_rule,
       length(body) as body_len
  from public.edu_refine_rules
 order by id desc
 limit 5;
