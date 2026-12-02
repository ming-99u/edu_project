## 무엇을 바꿨나

### 1. 수집 실패 1건의 원인을 고쳤다 — NUL 문자
PR #11 이 남긴 로그가 원인을 그대로 찍었다([run 46827294130](https://github.com/ming-99u/edu_project/actions/runs/46827294130)):

```
! 실패 jbe_budget:1030923 · 반영: SupabaseError: POST rpc/edu_upsert_program 실패(HTTP 400)
  {"code":"22P05","details":"\u0000 cannot be converted to text.","message":"unsupported Unicode escape sequence"}
```

전북 `맞춤형복지 단체보험 청구안내문` 첨부(PDF)에서 온 **NUL 문자(U+0000)** 를 Postgres `text` 칸이 받지 못해 그 글만 빠지고 `errors=1` 로 런이 빨개졌다.

- `normalize.strip_control` / `deep_strip` 추가 → ① 본문 정리(`clean`) ② `NormalizedProgram.to_dict()` ③ DB payload 경계(`upsert_payload`/`refined_payload`)에서 제어문자를 지운다. **줄바꿈·탭은 남긴다.**
- 테스트: `test_payload_drops_nul_characters`.

### 2. 맞춤형복지 계산기 값을 지침에서 자동으로 갱신 (004 + 파이프라인 + 화면)
계산기 값은 `web/lib/calc-welfare.ts` 에 손으로 옮긴 상수라, 교육청이 지침을 고쳐도 아무도 그 파일을 고치지 않으면 옛 값을 계속 보여 준다.

- **`pipeline/sql/004_calc_rules.sql`** — `edu_calc_rules(kind, code, status applied|pending, payload jsonb, year, verified, source_*)` + 공개 view `edu_calc_rules_public`(applied 만) + RPC `edu_upsert_calc_rule`(멱등).
- **`pipeline/src/edu_data/calc_rules.py`** — 지침 글에서 배정 점수를 **규칙(정규식)만으로** 뽑는다. 키·AI 불필요 → 매일 워크플로·스케줄 작업·사람이 돌려도 같은 결과.
- **`python -m edu_data calc-rules --in … [--db|--dry-run]`** — 후보를 판정해 DB 에 쓴다.
- **`collect --calc-out data/calc_rules.json`** — 첨부 전문(최대 8,000자)을 들고 있을 때 뽑아 둔다(저장되는 본문은 2,500자로 잘리므로).
- **화면** — `web/lib/calc-rules.ts` 가 DB 값(있으면)을 코드 기본값 위에 **뽑힌 칸만** 덮고, 계산은 `calcWelfare(input, offices)` 로 그 값으로 한다. 004 미적용·표 조회 실패·빌드 중 env 없음에서는 코드 기본값으로 안전하게 떨어진다.

**안전 규칙** — 값이 조금 틀리면 계산기가 자신 있게 틀린 답을 보여 주는 화면이라, 다음을 **모두** 만족할 때만 `applied` 로 쓴다. 나머지는 `pending`(화면에 안 나감, 사람이 확인):
1. 한 교육청 값을 통째로 뽑았다 (기본 + 배우자 + 직계존속 + 첫째 자녀)
2. 교육공무직 전용 지침이 아니다 (충북 교육공무직 기본 650점 같은 값은 공무원·교원에게 틀리다)
3. 지금 값보다 새 연도이거나, 같은 연도인데 숫자가 같다 (같은 해 숫자 충돌은 사람 확인)

### 3. 최신순 20건 컷에서 소스가 통째로 사라지지 않게
`collect --per-source`(기본 1) — 소스별 최신 1건을 예약하고 남은 자리를 최신순으로 채운다. 신규 게시판(서울·경남 등)의 지침 글은 몇 달에 1건이라 다른 게시판의 최신 글에 밀려 그 게시판이 0건이 되던 문제.

## 확인한 실제 값 (2026-12-02, 이 코드로 지침 원문에서 뽑은 결과)

| 교육청 | 기본 | 근속 | 가족(배우자·직계존속·자녀1·2·3+) |
|---|---|---|---|
| 서울 (`2026년 공무원 및 기간제교원 맞춤형복지 업무처리 지침`) | 1,100 | 0~10년 일괄 100, 11년차부터 10점, 최고 350 | 200·100·100·200·300 |
| 충북 (`2026년 공무원/기간제교원 맞춤형복지제도 운영계획`) | 1,000 | 1년당 10점, 최고 300 | 100·50·50·100·200 |

서울 값은 코드에 박혀 있던 상수와 **한 칸도 다르지 않다** — 탐지 규칙이 지침을 제대로 읽는다는 확인이다. 충북은 지금까지 국가 기준(기본 400점) 참고값이었는데, 이 지침으로 실제 값이 들어간다.

## 검증

| 검사 | 결과 |
|---|---|
| `python -m unittest discover -s tests` (pipeline) | **127 passed** (기존 108 + 신규 19) |
| `web/tests/calc-welfare.test.cjs` | **ok** (신규 1블록 — DB 값 덮어쓰기·범위 밖 값·부분 payload) |
| `ruff check` (변경 파일) | 통과 (리포 전체 92건은 기존 파일 것 — 린트 게이트가 아니라 CI 에 없음) |

## 머지한 뒤 할 일 (사람)

1. **`pipeline/sql/004_calc_rules.sql` 을 Supabase SQL Editor 에서 실행** — 안 해도 사이트는 그대로 돌고 계산기는 코드 기본값을 쓴다. 실행하면 `calc-rules` 가 매일 값을 갱신한다.
2. **`.github/workflows/daily-collect.yml` 에 계산기 단계 추가** — GitHub App 에 `workflows` 권한이 없어 `.github/workflows` 는 푸시할 수 없다. 같은 내용을 **`docs/workflows/daily-collect.yml`** 에 넣어 두었으니, GitHub 웹에서 그 파일을 열어 전체를 복사해 `.github/workflows/daily-collect.yml` 에 그대로 붙여넣고 커밋하면 된다(이 리포의 기존 방식).
   - 바뀐 곳: ① `collect` 명령에 `--calc-out data/calc_rules.json` ② `계산기 기준값 반영 (004)` 단계 추가 ③ 스냅샷 보관 `path` 에 `pipeline/data/calc_rules.json`

## 참고: 이번에 확인한 0건 소스

- **서울(sen_welfare)** — 오늘은 0건이 아니었다(10건 수집, 최종 20건에 지침 3건 포함). 다만 구조상 다른 날 밀릴 수 있어 `--per-source` 로 막았다.
- **경남(gne_biz)** — 20건 컷이 아니라 **수집 단계**에서 0건. 최신 10건이 정보공개심의회·건설엔지니어링 등이라 `title_keywords`(복지·복무·수당…)에 하나도 안 걸리고, 이 CMS(오픈웍스)는 `list_url` 이 2장부터 빈 값을 돌려주도록 되어 있어(`q_currPage` GET 은 370바이트 빈 페이지) 다음 장의 옛 지침 글을 읽지 못한다. → **POST 폼 페이징(`csrfToken`+`q_currPage`) 구현 또는 게시판별 키워드 재조정**이 필요하다. 이 PR 범위 밖.

🤖 Generated with Pickle
