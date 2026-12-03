## 무엇을 고쳤나

2026-12-04 교원모아 점검에서 나온 **팁 품질 문제**와 **계산기·에이전트 자료** 문제를 함께 고쳤습니다.
(PR #22 머지 뒤 `main` 최신에서 땄습니다.)

### 1. 자동 팁 품질 게이트 (`pipeline/src/edu_data/reviews.py`)
게시 중이던 팁 4건(비정규직 글에 건강가정사 팁, 학습휴가에 난임휴직 팁, 제목 중복, "않어요" 어미)이 다시 올라오지 않게 네 가지를 막습니다.

| 규칙 | 내용 |
|---|---|
| ① 주제 일치 | 원문 제목·본문과 대상 공고에 주제 **핵심 낱말**(`program_keywords`)이 하나도 없으면 차단. 기존에는 `복지`·`신청` 같은 넓은 낱말 하나로 통과했다(`relevant()`를 핵심 낱말 기준으로 변경). 공고 첨부까지 확인 |
| ② 원문 재사용 | 같은 `source_key`를 **다른 주제·다른 공고**에 붙이지 못한다(같은 주제·같은 공고 갱신은 허용) |
| ③ 제목 중복 | 지금 DB에 있는 제목과 같으면(공백·문장부호만 다른 것 포함) 차단. 제목 문구를 8종 + 본문 맞춤 9종으로 늘려 중복 확률 자체를 줄임 |
| ④ 어미 사전 | `않어요`·`되요`·`됬`·`됀`·`했슴` 등 오탈자와, `…지목됐음` 같은 **기사체 전언**을 차단 |

- `validate_tip(...)`에 `program`·`existing`·`source_title` 인자를 더했습니다(기존 호출은 그대로 동작).
- `reviews`(수집·각색)와 `reviews-apply`(DB 반영) 양쪽에서 같은 게이트를 씁니다. `reviews-apply`는 DB의 기존 제목·원문 키를 한 번 읽어 비교합니다(`Supabase.review_index`).

### 2. 게시된 팁 점검·내리기 CLI (`reviews-audit`, `reviews-hide`)
- `python -m edu_data reviews-audit --out data/review_audit.json` — 게시된 팁 전체를 같은 게이트로 다시 보고, 문제가 있는 행(id·제목·사유)을 출력합니다.
- `python -m edu_data reviews-hide --ids <id,id> --reason "…"` — 행을 **지우지 않고** `is_hidden=true`로 내립니다(공개 view에서 바로 빠지고, 되돌릴 수 있습니다).
- 실행용 워크플로 사본: `docs/workflows/review-cleanup.yml`.
  ⚠️ 이 저장소의 GitHub 연결에는 **workflows 쓰기 권한이 없어** `.github/workflows/`에 직접 올리지 못했습니다.
  GitHub 웹에서 `.github/workflows/review-cleanup.yml` 파일을 만들어 `docs/workflows/review-cleanup.yml` 내용을 붙여 넣으면, `audit`·`hide`를 손으로 실행할 수 있습니다.

### 3. 계산기 "내 교육청 자료" 라벨 정정 (`web/lib/db.ts`, `web/components/CalcRelatedPrograms.tsx`)
부산을 골라도 전북·경기·충북 자료가 "부산교육청의 운영지침"으로 보이던 문제입니다.
- `listCalcRelatedPrograms`가 자료마다 `origin`(`office`·`national`·`other`)을 함께 돌려줍니다.
- 화면 문구를 사실에 맞게 바꿨습니다 — `부산교육청 자료 1건과 다른 교육청·전국 참고 자료 2건이에요`, 자료가 없으면 `부산교육청 자료는 아직 없어서 다른 교육청·전국 참고 자료 3건을 보여 드려요`.
- 카드마다 `부산 자료 · 전국 공통 · 다른 교육청 참고` 배지를 붙였습니다(예전 응답에는 배지 없음).

### 4. 기계 판독용 `/calc-rules.json` + `llms.txt` 연결
- 새 라우트 `web/app/calc-rules.json/route.ts`: 계산기와 **같은 함수**(`loadWelfareOffices`)로 만든 17개 교육청 값(기본·근속·가족·추가 점수, `verified`, 근거 원문, 기간·청구 마감)과 전국 공통 연가·육아시간 기준을 JSON으로 공개합니다.

```
GET https://edu.mmooaa.com/calc-rules.json
{ "welfare": { "offices": [ { "code": "경기", "base": 1050, "verified": true, ... } ] },
  "leave": { "table": [...], "max_compensation_days": 20 }, "childcare": {...} }
```
- `llms.txt` 상단에 **기계 판독 자료** 절을 추가하고 `/calc-rules.json`·`/sitemap.xml`·`/rss.xml`·`/open`을 링크했습니다.

### 5. 복무·휴가 지침 확보 — 제주특별자치도교육청 총무과 자료실 (`pipeline/src/edu_data/sources/jje.py`)
복무·휴가가 3건(부산)뿐이라 5건 미만 noindex였습니다. 제주교육청 RFC CMS(`/board/list.jje`) 어댑터를 새로 붙여 **복무·휴가 지침 5건**을 확보했습니다.

- 라이브 확인(2026-12-04): 목록 200, 제목 필터 통과 7건 중 복무·휴가 5건 —
  유연근무제·포상휴가·장기재직휴가·시간외근무 연가전환 운영지침 + 당직근무 시행내규.
- 첨부 추출까지 실제로 돌려 봤습니다: 7건 · 첨부 7건 · 37,344자.
  규칙 가공만으로 **포상휴가·장기재직휴가·시간외근무 연가전환 3건이 공개 기준 통과**(유연근무·당직은 상단 요약이 얇아 보류).
- `pick_balanced`에 `per_source_map`을 더해 이 게시판만 `min_per_run=4`로 자리를 예약합니다(지침은 몇 달에 1건이라 최신순 컷에 밀림). 다음 수집부터 부산 3 + 제주 2~3 = **5건 이상**이 되어 허브 색인이 열릴 것으로 봅니다.

## 검증
- `pytest` 대신 `python -m unittest discover -s tests`: **157 passed** (새 테스트 12건 포함 — 게이트 8, 제주 파서 4).
- `web` 쪽 `tsc`·`eslint`·`npm test`는 이 실행 환경에 Node가 없어 로컬 확인을 못 했고, GitHub Actions CI(`web`·`pipeline`) **둘 다 pass** 로 확인했습니다.

## 머지 후 할 일
1. 다음 06:40 수집에서 제주 복무·휴가 지침이 들어오는지, `/category/leave`가 5건 이상이 되어 색인이 열리는지 확인(다음 배포 후).
2. 잘못된 팁 4건 내리기 — 위 `review-cleanup.yml`을 GitHub 웹에서 올린 뒤 `audit` → `hide`.
