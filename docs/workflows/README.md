# 워크플로 파일

실제로 도는 파일은 `.github/workflows/` 에 있고, 이 폴더(`docs/workflows/`)는 같은 내용의 사본이다.
워크플로를 고칠 때는 **두 곳을 같이** 고친다. (에이전트의 GitHub App 에 workflows 쓰기 권한이 없는
환경에서는 `.github/workflows/` 푸시가 403 으로 막힌다 — 그때는 여기 사본을 GitHub 웹에서 옮겨 넣는다.)

| 파일 | 언제 | 하는 일 |
|---|---|---|
| `ci.yml` | push·PR | `tsc`, `eslint`, `npm test`, `unittest` |
| `daily-collect.yml` | 손으로(dispatch)만 — 예약 크론 없음(2026-12-26) | 게시판 수집 + 첨부 추출(전문) + 규칙 가공(초안) + **검증(통과분만)** Supabase 반영(새 글은 비공개 `pending`) + 원문 전문 다시 채우기(`source-refill`, 하루 10건) + AI 가공 대기열 내보내기. 마감·취소·은퇴로 내려간 글이나 해설 갱신, 분야 재판정(`분야 재판정 N건 정정`), 새 팁(`reviews-apply` inserted)이 있으면 `cloudflare-deploy.yml` 을 불러 사이트를 다시 배포한다(2026-12-26 · 재판정 2026-12-28) |
| `ai-apply.yml` | 피클이 결과를 올리면(dispatch)·매일 09:25 KST 안전망·손으로 | 피클이 쓴 AI 2차 가공 결과를 검사·반영하고 **통과한 새 글을 공개**, 이어서 다음 묶음을 내보낸 뒤 공개·갱신분이 있으면 사이트를 다시 배포한다 — `docs/ai-refine.md` |
| `refine.yml` | 손으로 | DB 대기열 → `refined.json` artifact |
| `apply-refined.yml` | 손으로 | `refined.json` artifact → Supabase 반영 (+ IndexNow 알림) |
| `cloudflare-deploy.yml` | main push(web 변경)·손으로 | R2 버킷 준비 → 빌드·배포 → Worker 비밀값 넣기 |
| `review-cleanup.yml` | 손으로만(스케줄 없음) | 게시된 후기·팁을 품질 게이트로 점검(`audit`, 기본값 — 읽기만)하고 잘못 붙은 행을 내린다(`hide`·`hide-failed` — 운영 사이트에서 숨김 `is_hidden=true`, 되돌릴 수 있음). 12-04부터 새 후기는 `reviews-apply` 가 같은 게이트로 거르므로, 그 전에 실린 후기를 훑을 때 쓴다 |

## 하루 한 번만 수집한다 (2026-12-06)

수집 명령(`collect`)은 **오늘(KST) 이미 정상 수집한 게시판 소스를 건너뜁니다.** 수동 실행 뒤 예약 크론이 또 돌아
같은 게시판을 두 번 두드리던 일을 막습니다. 수집 이력은 첨부 캐시 폴더
(`pipeline/tmp/attachments/.collect-state.json` — `actions/cache` 가 실행 사이에 보존)에 남고,
날짜는 UTC 로 적힌 값을 KST 로 바꿔 비교합니다. 실패만 한 소스는 막지 않고 다시 받습니다.
정말 한 번 더 받으려면 `collect --force`.
워크플로 파일은 고칠 필요가 없습니다 — 가드는 코드(`pipeline/src/edu_data/collect_guard.py`) 안에 있습니다.
건너뛴 소스뿐인 실행은 빈 스냅샷(`[]`)을 써 두어 뒤 단계(반영·후기)가 그대로 돕니다.

## 넣어야 하는 값 (Settings → Secrets and variables → Actions)

**Secrets — 이 세 개만 넣으면 배포·수집이 돈다**

| 이름 | 값 |
|---|---|
| `CLOUDFLARE_API_TOKEN` | Cloudflare → My Profile → API Tokens → 템플릿 `Edit Cloudflare Workers` (복지모아와 같은 토큰을 써도 된다) |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare 대시보드 주소창의 32자리 |
| `SUPABASE_SERVICE_ROLE_KEY` | 복지모아 Supabase 프로젝트 → Settings → API → `service_role` |
| `INDEXNOW_KEY` (선택) | 새 글 주소를 검색 엔진에 알리는 열쇠(IndexNow). 값은 `web/public/<키>.txt` 파일 이름과 같아야 한다 — 지금 저장소에 있는 키 `08f4741497752f14f7e6daa1c90f28f5`. 없으면 알림만 건너뛴다 |

- 없으면 배포·DB 반영은 **건너뛴다**(빨간 X 가 아니라 안내만 남는다). 넣은 뒤 Actions → Run workflow.
- `AUTH_SECRET` 은 선택이다. 비워 두면 첫 배포 때 한 번 만들어 Worker 에만 넣는다.
- 구글 로그인은 `GOOGLE_CLIENT_ID`·`GOOGLE_CLIENT_SECRET`(또는 `GOOGLE_OAUTH_CLIENT_ID`·
  `GOOGLE_OAUTH_CLIENT_SECRET`) Secret 쌍을 넣으면 켜진다. 배포 워크플로가 빌드와 Worker
  비밀값에 함께 전달하고, 없으면 구글 버튼은 "준비 중"으로만 보인다. Google 쪽 승인된
  리디렉션 URI 는 `https://edu.mmooaa.com/api/auth/callback/google` 다.
- Supabase 주소는 복지모아 프로젝트 주소가 기본값이라 따로 넣지 않아도 된다(`SUPABASE_URL` Secret 이나
  `NEXT_PUBLIC_SUPABASE_URL` Variable 로 바꿀 수 있다).

**Variables — 전부 선택**

| 이름 | 기본값 |
|---|---|
| `NEXT_PUBLIC_URL` | `https://edu.mmooaa.com` — 도메인을 붙이면 그 주소로 바꾼다 |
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

## 2026-12-02 적용 필요 — 현장 후기·팁 수집 단계

GitHub 앱에 `workflows` 쓰기 권한이 없어 PR 에서 `.github/workflows/daily-collect.yml` 을 바꾸지 못했습니다.
아래 두 가지를 GitHub 웹 편집(브랜치 `main`, 연필 아이콘)으로 넣어 주세요. (`docs/workflows/daily-collect.yml`
에는 이미 반영된 사본이 있습니다 — 통째로 붙여넣어도 됩니다.)

1) `refine` 명령에 `--db-rules` 추가 — 운영자 규칙(`edu_refine_rules`)의 스위치를 읽는다.

```yaml
          python -m edu_data refine --in data/pending_refine.json --out data/refined.json --db-rules
```

2) `스냅샷 보관` 단계 **앞**에 후기·팁 단계 추가 (키가 없으면 CLI 가 스스로 건너뜁니다).

```yaml
      - name: 후기·팁 수집 (블로그 → 각색 → DB)
        env:
          PYTHONPATH: src
          SUPABASE_URL: ${{ secrets.SUPABASE_URL || vars.NEXT_PUBLIC_SUPABASE_URL || 'https://qrxqfntxfclczibcwgli.supabase.co' }}
          SUPABASE_SERVICE_ROLE_KEY: ${{ secrets.SUPABASE_SERVICE_ROLE_KEY }}
          NAVER_SEARCH_CLIENT_ID: ${{ secrets.NAVER_SEARCH_CLIENT_ID }}
          NAVER_SEARCH_CLIENT_SECRET: ${{ secrets.NAVER_SEARCH_CLIENT_SECRET }}
        run: |
          python -m edu_data reviews --programs data/programs.json --limit 2 --out data/reviews.json
          if [ -z "$SUPABASE_SERVICE_ROLE_KEY" ]; then
            echo "::notice::SUPABASE_SERVICE_ROLE_KEY 가 없어 후기 반영을 건너뜁니다."
            exit 0
          fi
          python -m edu_data reviews-apply --in data/reviews.json || true
```

3) 같은 파일의 `스냅샷 보관` 경로에 `pipeline/data/reviews.json` 한 줄 추가.

`NAVER_SEARCH_CLIENT_ID` / `NAVER_SEARCH_CLIENT_SECRET` 은 **NAVER API HUB**(네이버클라우드 콘솔 →
Application Services → NAVER API HUB → Application 등록)의 인증 정보입니다. 개발자센터 네이버 로그인 키로는
호출되지 않습니다. 넣지 않아도 수집·가공은 그대로 돌고 후기 단계만 건너뜁니다.
