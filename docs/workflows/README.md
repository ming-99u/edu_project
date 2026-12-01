# 워크플로 파일

실제로 도는 파일은 `.github/workflows/` 에 있고, 이 폴더(`docs/workflows/`)는 같은 내용의 사본이다.
워크플로를 고칠 때는 **두 곳을 같이** 고친다. (에이전트의 GitHub App 에 workflows 쓰기 권한이 없는
환경에서는 `.github/workflows/` 푸시가 403 으로 막힌다 — 그때는 여기 사본을 GitHub 웹에서 옮겨 넣는다.)

| 파일 | 언제 | 하는 일 |
|---|---|---|
| `ci.yml` | push·PR | `tsc`, `eslint`, `npm test`, `unittest` |
| `daily-collect.yml` | 매일 21:40 UTC (06:40 KST) | 게시판 수집 + 첨부 추출 + 가공 + **검증(통과분만)** Supabase 반영 |
| `refine.yml` | 손으로 | DB 대기열 → `refined.json` artifact |
| `apply-refined.yml` | 손으로 | `refined.json` artifact → Supabase 반영 |
| `cloudflare-deploy.yml` | main push(web 변경)·손으로 | R2 버킷 준비 → 빌드·배포 → Worker 비밀값 넣기 |

## 넣어야 하는 값 (Settings → Secrets and variables → Actions)

**Secrets — 이 세 개만 넣으면 배포·수집이 돈다**

| 이름 | 값 |
|---|---|
| `CLOUDFLARE_API_TOKEN` | Cloudflare → My Profile → API Tokens → 템플릿 `Edit Cloudflare Workers` (복지모아와 같은 토큰을 써도 된다) |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare 대시보드 주소창의 32자리 |
| `SUPABASE_SERVICE_ROLE_KEY` | 복지모아 Supabase 프로젝트 → Settings → API → `service_role` |

- 없으면 배포·DB 반영은 **건너뛴다**(빨간 X 가 아니라 안내만 남는다). 넣은 뒤 Actions → Run workflow.
- `AUTH_SECRET` 은 선택이다. 비워 두면 첫 배포 때 한 번 만들어 Worker 에만 넣는다.
- Supabase 주소는 복지모아 프로젝트 주소가 기본값이라 따로 넣지 않아도 된다(`SUPABASE_URL` Secret 이나
  `NEXT_PUBLIC_SUPABASE_URL` Variable 로 바꿀 수 있다).

**Variables — 전부 선택**

| 이름 | 기본값 |
|---|---|
| `NEXT_PUBLIC_URL` | `https://edu-project.bokji-alimi.workers.dev` — 도메인을 붙이면 그 주소로 바꾼다 |
| `NEXT_PUBLIC_OPERATOR_NAME` | `교원모아` |
| `NEXT_PUBLIC_CONTACT_EMAIL` | 없음 |
| `NEXT_PUBLIC_ADSENSE_ID`, `NEXT_PUBLIC_GA_ID`, 사이트 인증 값 | 없음 |

## Cloudflare 화면에서 따로 할 일이 없다

배포 워크플로가 대신 한다.

- R2 버킷 `edu-project-inc-cache` 가 없으면 만든다.
- 배포 뒤 Worker 비밀값 `SUPABASE_URL`·`SUPABASE_SERVICE_KEY`·`AUTH_SECRET` 을 넣는다.
- 도메인 연결만 직접 한다: Workers & Pages → `edu-project` → Settings → Domains & Routes → Custom domain.

## 처음 한 번

```bash
# 로컬에서 (키는 셸 환경변수로만)
cd pipeline
PYTHONPATH=src python -m edu_data collect --source all --pages 1 --limit 5 --attachments 0 --out data/programs.json
PYTHONPATH=src python -m edu_data refine --in data/programs.json --out data/refined.json --flat
SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... PYTHONPATH=src python -m edu_data apply-refined --in data/refined.json
```
