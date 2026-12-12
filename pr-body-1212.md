## 무엇을 고치나

2026-12-12 4개 사이트 통합 점검(`_chk1212/REPORT.md`)에서 교원모아 항목으로 남은 4가지를 고칩니다. 열려 있는 **PR #49 는 건드리지 않았고**, 머지·배포도 하지 않습니다.

| # | 점검에서 본 것 | 이 PR |
|---|---|---|
| 1 | `pen-job-1186245` 가 `기간 확인` — 본문 `기간: 2026.12.11.(금) 16:00 ～ 2026.12.16.(수) 10:00` 의 전각 물결표를 못 읽음 | 기간 파서가 `～`(U+FF5E)·`〜`(U+301C) 를 읽음 |
| 2 | `/calculator/welfare?office=경기&years=12…` 응답이 기본 화면과 **md5 동일**(124,722B) → 에이전트가 서울·1,300점을 인용 | 조건이 붙은 요청은 서버가 계산한 결과를 HTML 로 |
| 3 | `JobPosting.hiringOrganization` 이 늘 교육청 / 카드 리드가 `…공고 ※ 기타 자세한 사항은 공고문을 참조바랍니다.` | 고용주는 제목·본문의 채용 학교 / 리드는 상투어·제목 중복 제거 |
| 4 | `/open` `기간 확인 34건`(실체는 지침·매뉴얼) · `/timeline` `2026-11-30 확인`(12일 경과) · `/compare` `확인 2026-12-02` | `지침·자료` 로 분리 / 근거 확인일 옆에 **자료 갱신일** 병기 |

## 1. 전각 물결표 기간 (`pipeline/src/edu_data/normalize.py`, `refine.py`)

구분자 문자 클래스가 `[~∼\-–]` 라 `～`·`〜` 를 못 읽었습니다. `_RANGE_SEP = [~∼\-–～〜]` 로 묶고, `refine.py` 의 `_PERIOD_RANGE`(해설 '언제' 칸)와 라벨 없는 한 줄 기간 판정도 같이 고쳤습니다.

## 2. 계산기 조건별 결과 (`web/middleware.ts`, `web/app/calculator/welfare/result/`)

계산은 원칙대로 브라우저에서만 하지만(개인정보·Workers CPU 10ms, `docs/isr-cache.md`), **조건이 붙은 주소의 HTML 이 기본값을 답으로 내주는 것**은 그대로 둘 수 없었습니다. llms.txt 가 안내한 예시 주소(`?office=경기&years=12&spouse=1&children=2`)에서 AI가 서울 1,300점을 인용하고 있었습니다.

- `middleware.ts`: 계산기 파라미터(`office`·`years`·`spouse`…)가 **하나라도 붙은** `/calculator/welfare` 요청만 `/calculator/welfare/result` 로 rewrite. 파라미터가 없거나 `utm_*` 만 붙으면 지금처럼 **정적 HTML** 이 답합니다(정적 캐시·CPU 전략 유지).
- `result/page.tsx`: 서버에서 화면 계산기와 **같은 함수**(`lib/calc-welfare.ts`)로 계산해 조건·결과·계산 내역·근거를 HTML 로 그립니다. 계산기 자체는 `CalcMountOnly` 로 브라우저에서 붙여 서버 HTML 을 가볍게 둡니다(입력값은 예전처럼 `window.location.search` 로 채워집니다).
- 확인하지 못한 교육청은 `참고값` 이라고 결과 문장에 그대로 적습니다.
- 연가·육아시간 계산기는 기본 HTML 에 결과 숫자가 없어("임용일을 고르면 결과가 나와요") 같은 오답 인용 위험이 없어 이번에는 넣지 않았습니다.

## 3. 채용 고용주·카드 리드

- `hiringOrgName()` — 제목 → 본문 순으로 학교·기관 이름을 찾습니다. `2027년 부산체육고등학교 …` → `부산체육고등학교`, `2026학년도부산맹학교 …`(연도가 붙은 표기) → `부산맹학교`. 못 찾으면 지금처럼 담당 교육청.
- `normalize.tidy_summary()` / `lib/site.ts cleanSummary()` — `※ 기타 자세한 사항은 공고문을 참조바랍니다`·`붙임과 같이 안내드립니다` 같은 상투어와 제목 되풀이를 걷어 내고, 남는 게 없으면 **빈 문자열**로 돌려 카드가 지원대상을 대신 보여 주게 합니다(같은 말을 두 번 보이지 않게). 파이프라인이 다음 수집부터 DB 값을, 화면은 이미 공개된 옛 값도 같은 기준으로 걸러 냅니다(`ProgramCard`·상세 리드·JSON-LD description·`llms.txt`·공유 문구).

## 4. `/open` 기간 구분 과 `/timeline`·`/compare` 확인일

- `buildOpenHub()`: 날짜가 없고 **자료형(지침·운영계획·매뉴얼·서식)** 인 글은 `기간 확인` 이 아니라 새 묶음 `지침·자료` 로 셉니다(판정은 `lib/doc-type.ts` 공통 창구). 화면에 `지침·매뉴얼 (신청 기간 없음)` 섹션을 더하고 요약 줄에도 `지침·자료 N건` 을 넣었습니다.
- 마감 칸이 비어 있어도 요약에 `매월 1~15일 신청` 처럼 적힌 글은 `상시` 로 셉니다(`매월 25일 지급` 같은 지급 문구는 제외).
- `/timeline`·`/compare`: 근거 확인일(내용 기준일)은 그대로 두고, **자료를 마지막으로 다시 확인한 날**(`latestProgramCheckedAt()`, DB의 `collected_at`/`refined_at` 최댓값)을 함께 적었습니다. `/compare` 배지는 `확인` → `근거 확인` 으로 뜻을 밝혔습니다.

## 검증

- `python -m unittest discover -s pipeline/tests`: **354 passed** (새 테스트: 전각 물결표 4건, 요약 정리 5건, 파이프라인 요약 대체 2건)
- `web`: `tsc --noEmit` 오류 0(이 환경에서 받은 의존성 기준), `eslint .` 오류 0, `tests/*.test.cjs` 전부 통과 (새 테스트: `calc-result`·`site-summary`, `open-hub`·`job-posting` 확장)
- 이 환경에서는 `next build` 가 실행되지 않아(네이티브 바이너리 bus error) **배포 빌드는 확인하지 못했습니다.**

## 머지 뒤에 볼 것

1. 다음 06:40 수집·가공에서 DB 요약이 새 규칙으로 다시 쓰입니다. 본문 지문이 같아 upsert 가 `unchanged` 로 빠지는 글은 요약이 옛 값으로 남습니다(PR #49 가 그 분기를 넓히는 중 — 이 PR 과 겹치지 않게 손대지 않았습니다). 화면은 `cleanSummary` 가 먼저 걸러 줍니다.
2. `pen-job-1186245` 의 기간은 **다음 수집에서** 채워집니다(이미 저장된 행은 재수집 전까지 '기간 확인').
3. `/calculator/welfare/result` 는 `force-dynamic` 이라 파라미터가 붙은 요청만 SSR 합니다. 크롤러가 조건 주소를 대량으로 훑으면 CPU 를 봐야 하니, 배포 뒤 `exceededResources` 추이를 한 번 확인해 주세요.
