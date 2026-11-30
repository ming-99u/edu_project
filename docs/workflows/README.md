# 워크플로 파일 — GitHub 에 올리는 방법

GitHub App 권한상 이 저장소의 `.github/workflows/*.yml` 로 바로 push 하면 403 이 난다.
그래서 실제 파일은 여기(`docs/workflows/`)에 두고, **GitHub 웹에서** 옮겨 넣는다.

| 파일 | 언제 | 하는 일 |
|---|---|---|
| `ci.yml` | push·PR | `tsc`, `eslint`, `npm test`, `pytest` |
| `daily-collect.yml` | 매일 21:40 UTC (06:40 KST) | 게시판 수집 + 첨부 추출 + 가공 + Supabase 반영 |
| `refine.yml` | 손으로 | DB 대기열 → `refined.json` artifact |
| `apply-refined.yml` | 손으로 | `refined.json` artifact → Supabase 반영 |
| `cloudflare-deploy.yml` | main push(web 변경) | Cloudflare Workers 배포 |

## 옮기는 순서 (웹에서)

1. 저장소 → **Add file → Create new file**
2. 파일 이름에 `.github/workflows/ci.yml` 을 그대로 입력한다 (`/` 를 치면 폴더가 만들어진다)
3. 이 폴더의 `ci.yml` 내용을 복사해 붙여 넣고 **Commit changes**
4. 같은 방법으로 나머지 4개를 옮긴다 (`daily-collect.yml`, `refine.yml`, `apply-refined.yml`, `cloudflare-deploy.yml`)
5. **Settings → Secrets and variables → Actions**
   - Secrets: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `AUTH_SECRET`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`
   - Variables: `NEXT_PUBLIC_URL=https://edu.mmiinngg.com`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_OPERATOR_NAME`, `NEXT_PUBLIC_CONTACT_EMAIL`(+ 애드센스·GA ID)
6. Actions 탭 → `매일 수집` → **Run workflow** 로 한 번 손수 돌려 본다 (첨부 2개만 읽도록 값을 작게)

## 처음 한 번

```bash
# 로컬에서 (키는 셸 환경변수로만)
cd pipeline
PYTHONPATH=src python -m edu_data collect --source all --pages 1 --limit 5 --attachments 0 --out data/programs.json
PYTHONPATH=src python -m edu_data refine --in data/programs.json --out data/refined.json --flat
SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... PYTHONPATH=src python -m edu_data apply-refined --in data/refined.json
```
