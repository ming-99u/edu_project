# 처음 설정 — 교원모아

순서대로 하면 빈 저장소에서 사이트·수집·배포까지 이어집니다.

## 0. 준비물

| 무엇 | 어디서 |
|---|---|
| Supabase 프로젝트 | **복지모아(gov_project)와 같은 프로젝트**를 쓴다 — 교원모아 테이블은 전부 `edu_` 접두사라 섞이지 않는다 |
| Cloudflare 계정 | Workers 무료 플랜 |
| GitHub 저장소 | `ming-99u/edu_project` (이 저장소) |

## 1. Supabase 스키마

복지모아 Supabase 프로젝트의 **SQL Editor** 에서 순서대로 실행합니다 (여러 번 실행해도 됩니다).
만드는 것은 전부 `edu_` 로 시작합니다(`edu_programs`·`edu_members`·`edu_community_posts` …).
복지모아(`programs`·`members` …)·비즈모아(`biz_…`) 테이블은 건드리지 않습니다.

1. `pipeline/sql/001_edu_schema.sql`
2. `pipeline/sql/002_community.sql`
3. `pipeline/sql/003_program_reviews.sql` — 현장 후기·신청 팁(공개 view + `edu_upsert_review`).
   실행하지 않아도 사이트는 뜬다(그 칸이 빠질 뿐).

> RPC(`edu_upsert_program` 등) 본문을 고칠 때는 **001 의 함수 본문을 고치고 001 을 다시 실행**한다 —
> 이 저장소는 함수 본문을 001 한 곳에만 두고, 그 파일이 멱등이라 다시 돌리면 함수가 새 판으로 바뀐다.
> (본문을 고치고 이 실행을 빠트리면 파이프라인만 새 코드로 돌고 DB 는 옛 판으로 돈다.)

만든 뒤 **Project Settings → API** 에서 세 값을 확인합니다.

- `Project URL` → `NEXT_PUBLIC_SUPABASE_URL`, `SUPABASE_URL`
- `anon public` → `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- `service_role` → `SUPABASE_SERVICE_ROLE_KEY` (**서버·파이프라인 전용, 절대 브라우저에 넣지 않음**)

### 확인

```sql
select count(*) from edu_programs;                 -- 0
select * from edu_refine_rules where is_current;   -- 초기 규칙 1행
select proname from pg_proc where proname like 'edu_%';  -- edu_upsert_program, edu_apply_refined, edu_program_stats
```

## 2. 첫 수집 (로컬)

```bash
cd pipeline
pip install pypdf olefile

# 1) 게시판 몇 개만, 첨부도 2개만 읽어 본다
PYTHONPATH=src python -m edu_data collect --source cbe_welfare --pages 1 --limit 3 --attachments 2 --out data/programs.json

# 2) 가공 결과를 스냅샷에 합친다
PYTHONPATH=src python -m edu_data refine --in data/programs.json --out data/programs.json --flat

# 3) DB 에 넣는다
SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... PYTHONPATH=src python -m edu_data apply-refined --in data/programs.json
```

전체 소스를 한 번에:

```bash
PYTHONPATH=src python -m edu_data collect --source all --pages 1 --limit 20 --attachments 12 --out data/programs.json
```

> 첨부는 HWPX·HWP·PDF 지침서라 파일당 최대 12MB, 글당 2개까지만 읽습니다.
> 한 파일이 깨져도 그 글만 `warning` 으로 남고 수집은 계속됩니다.

## 3. 웹 환경변수

`web/.env.local` (로컬). 배포는 4번의 GitHub Secrets·Variables 를 쓴다. 사이트 코드가 읽는 DB 값의 이름은
`SUPABASE_URL`·`SUPABASE_SERVICE_KEY` 다(배포 워크플로가 `SUPABASE_SERVICE_ROLE_KEY` 를 이 이름으로 넘긴다):

```env
NEXT_PUBLIC_URL=https://edu.mmooaa.com
SUPABASE_URL=https://<project>.supabase.co
SUPABASE_SERVICE_KEY=<service role key>
AUTH_SECRET=<openssl rand -base64 32>
NEXT_PUBLIC_OPERATOR_NAME=<운영자 이름>
NEXT_PUBLIC_CONTACT_EMAIL=<문의 이메일>
NEXT_PUBLIC_ADSENSE_ID=ca-pub-...          # 애드센스 승인 뒤
NEXT_PUBLIC_GA_ID=G-...                    # 선택
RESEND_API_KEY=...                         # 비밀번호 재설정 메일(선택)
```

소셜 로그인은 키를 넣은 것만 켜집니다 (`KAKAO_CLIENT_ID/SECRET`, `NAVER_CLIENT_ID/SECRET`,
`GOOGLE_CLIENT_ID/SECRET` — 구글은 `GOOGLE_OAUTH_CLIENT_ID/SECRET` 쌍도 fallback 으로 받습니다.
아이디와 시크릿은 같은 쌍으로 넣어야 합니다).
Google OAuth 클라이언트에는 승인된 리디렉션 URI 로
`https://edu.mmooaa.com/api/auth/callback/google` 를 등록합니다.
운영 배포에서는 GitHub Secrets 에 `GOOGLE_CLIENT_ID`·`GOOGLE_CLIENT_SECRET`(또는
`GOOGLE_OAUTH_CLIENT_ID`·`GOOGLE_OAUTH_CLIENT_SECRET`)를 넣으면 배포 워크플로가
빌드와 Worker 비밀값에 함께 전달합니다. 키가 없으면 로그인·가입 화면의 구글 버튼은
"준비 중" 비활성으로만 보입니다.

## 4. 배포·수집 (GitHub Actions)

워크플로는 이미 `.github/workflows/` 에 있다. 저장소 **Settings → Secrets and variables → Actions** 에
Secrets 세 개만 넣으면 된다 — 자세한 표는 [`docs/workflows/README.md`](workflows/README.md).

1. `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `SUPABASE_SERVICE_ROLE_KEY` 를 넣는다.
2. Actions → `Cloudflare 배포 (edu-project)` → Run workflow. R2 버킷과 Worker 비밀값은 워크플로가 만든다.
   `web/wrangler.jsonc` 의 Worker·버킷 이름은 `edu-project`(`edu-project-inc-cache`)다 — 복지모아 이름(`gov-project`)을
   넣으면 배포가 운영 복지모아를 덮어쓴다.
3. Actions → `매일 수집 (교육청 게시판 → Supabase)` → Run workflow 로 첫 수집. 이후 매일 06:40 에 돈다.
4. 도메인은 Cloudflare → Workers & Pages → `edu-project` → Domains & Routes 에서 붙이고,
   Variables 의 `NEXT_PUBLIC_URL` 을 그 주소로 바꾼다.

## 6. 운영자 계정

가입 후 Supabase 에서 한 번만:

```sql
update edu_members set is_admin = true where email = '<운영자 이메일>';
```

`/admin` 에서 수집·가공 상태와 최근 변경, `/admin/analytics` 에서 애드센스 수익 지표를 봅니다.

## 문제가 생기면

| 증상 | 원인·해결 |
|---|---|
| 목록이 비어 있다 | `programs.status` 가 `published` 인지, RLS 정책(`programs public read`)이 있는지 |
| 상세에서 첨부가 안 보인다 | `guide.forms` 가 비었는지 — 첨부 URL 이 https 인지, `.hwp/.hwpx/.pdf` 인지 |
| `edu_upsert_program` 없음 | 001 스키마를 실행하지 않음 |
| 수집이 한 소스만 실패 | `python tools/verify_sources.py <code>` 로 그 게시판만 확인. 게시판 개편이면 `sources/__init__.py` 의 bbsId·mi 를 고친다 |
| 빌드가 `Bus error` | 이 작업 환경의 메모리 제약. `tsc`·`lint`·`npm test` 는 통과하므로 GitHub Actions 에서 빌드 |
