# 처음 설정 — 교원모아

순서대로 하면 빈 저장소에서 사이트·수집·배포까지 이어집니다.

## 0. 준비물

| 무엇 | 어디서 |
|---|---|
| Supabase 프로젝트 | https://supabase.com (무료 플랜으로 시작) |
| Cloudflare 계정 | Workers 무료 플랜 |
| GitHub 저장소 | `ming-99u/edu_project` (이 저장소) |

## 1. Supabase 스키마

Supabase 대시보드 → **SQL Editor** 에서 순서대로 실행합니다 (여러 번 실행해도 됩니다).

1. `pipeline/sql/001_edu_schema.sql`
2. `pipeline/sql/002_community.sql`

만든 뒤 **Project Settings → API** 에서 세 값을 확인합니다.

- `Project URL` → `NEXT_PUBLIC_SUPABASE_URL`, `SUPABASE_URL`
- `anon public` → `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- `service_role` → `SUPABASE_SERVICE_ROLE_KEY` (**서버·파이프라인 전용, 절대 브라우저에 넣지 않음**)

### 확인

```sql
select count(*) from programs;                 -- 0
select * from refine_rules where is_current;   -- 초기 규칙 1행
select proname from pg_proc where proname like 'edu_%';  -- edu_upsert_program, edu_apply_refined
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

`web/.env.local` (로컬) 또는 Cloudflare/GitHub Variables·Secrets:

```env
NEXT_PUBLIC_URL=https://edu.mmiinngg.com
NEXT_PUBLIC_SUPABASE_URL=https://<project>.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=<anon key>
SUPABASE_SERVICE_ROLE_KEY=<service role key>
AUTH_SECRET=<openssl rand -base64 32>
NEXT_PUBLIC_OPERATOR_NAME=<운영자 이름>
NEXT_PUBLIC_CONTACT_EMAIL=<문의 이메일>
NEXT_PUBLIC_ADSENSE_ID=ca-pub-...          # 애드센스 승인 뒤
NEXT_PUBLIC_GA_ID=G-...                    # 선택
RESEND_API_KEY=...                         # 비밀번호 재설정 메일(선택)
```

소셜 로그인은 키를 넣은 것만 켜집니다 (`AUTH_KAKAO_ID/SECRET`, `AUTH_NAVER_ID/SECRET`, `AUTH_GOOGLE_ID/SECRET`).

## 4. Cloudflare Workers

1. `web/wrangler.jsonc` 의 Worker 이름·R2 버킷 이름은 `edu-project`(`edu-project-inc-cache`)입니다. 복지모아 이름(`gov-project`)이 남아 있으면 배포가 운영 복지모아를 덮어쓰니 배포 전에 꼭 확인합니다.
2. 도메인 `edu.mmiinngg.com` 을 Worker 에 연결합니다 (Cloudflare → Workers → Custom Domains).
3. `docs/workflows/cloudflare-deploy.yml` 을 `.github/workflows/` 로 옮깁니다 (웹에서 복사).
4. Secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `SUPABASE_SERVICE_ROLE_KEY`, `AUTH_SECRET`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`
5. Actions → `Cloudflare 배포` 실행.

## 5. 매일 수집 예약

`docs/workflows/daily-collect.yml` 을 `.github/workflows/` 로 옮기고 Secrets 에 `SUPABASE_URL`·`SUPABASE_SERVICE_ROLE_KEY` 를 넣습니다.
매일 06:40 KST 에 `collect --source all` → `apply-refined` 가 돌아 새 글과 첨부 요약이 들어옵니다.

## 6. 운영자 계정

가입 후 Supabase 에서 한 번만:

```sql
update members set is_admin = true where email = '<운영자 이메일>';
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
