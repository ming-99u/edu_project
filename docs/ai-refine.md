# AI 2차 가공 — 피클·Claude(MCP) 공통

새 글은 **AI 가 쓴 해설이 검사를 통과한 뒤에만 공개**된다(복지모아와 같은 방식).
AI 는 피클(대기열 JSON)이든 Claude(MCP)든 **같은 함수 두 개**를 탄다 — `pipeline/src/edu_data/ai_refine.py`.

| | 가공할 글 받기 | 원문 조각 더 받기 | 쓴 결과 저장 |
|---|---|---|---|
| 코어 | `ai_refine.queue(db)` | `ai_refine.source_part(db, id, n)` | `ai_refine.apply(db, payload)` |
| 피클 | `tools/queue/queue.sh pull` (Actions 의 `ai-export` 가 올린 파일) | (파일에 조각이 전부 들어 있다) | `tools/queue/queue.sh push` → `ai-apply.yml` 이 `ai-apply` 실행 |
| Claude | MCP `refine_next(limit, budget_chars)` | MCP `refine_source(id, part)` | MCP `refine_save(items, skipped)` |

**고칠 때는 `ai_refine.py` 만 고친다.** 고를 글·규칙·검사·공개 조건을 `cli.py`·`mcp_server.py`·워크플로에 따로 넣지 않는다
(`tests/test_ai_refine.py` 의 `PairTest` 가 지킨다). 그래야 어느 쪽으로 돌려도 결과가 같다.

## 흐름

```
daily-collect.yml (06:40 KST)                         피클 또는 Claude
  collect → 규칙 가공(초안) → DB 반영
     새 글은 status='pending' (화면에 안 나옴)
  source-refill → 옛 한도로 잘린 글의 원문 다시 채우기 (하루 10건)
  ai-export → pipeline/queue 브랜치                ─▶ queue.sh pull / MCP refine_next (+ refine_source)
     pending_refine.json (글·규칙·초안·원문 조각)         원문 조각을 끝까지 읽고 rules·spec 대로 해설 작성
ai-apply.yml (dispatch · 09:25 안전망)             ◀─ queue.sh push / MCP refine_save (receipts 포함)
  ai_refine.apply: 확인표·검사 → 반영 → status='published'
  last_apply.json (결과)
  ai-export → 다음 묶음 (pending_refine.json 갱신)   ─▶ 다시 pull — 대기열이 빌 때까지 이어진다
  공개·갱신분이 1건 이상이면 cloudflare-deploy.yml 호출 → 화면·사이트맵 다시 만든다(404 캐시도 지운다)
```

- **상태**: `pending`(AI 대기, 비공개) → `published`. AI 가 올리지 않기로 한 글은 `skipped`(비공개, 원문이 바뀌면 다시 `pending`).
  `pending`·`skipped` 는 화면의 `VISIBLE_STATUS` 와 공개 RLS 정책에 없어서 목록·상세·사이트맵 어디에도 나오지 않는다. DB 스키마는 그대로다.
  규칙 게이트에 걸린 **새 자료형(지침·서식) 글**이 '적용대상·적용기간이 모두 비어 있음' 하나로만 막히면, 버리지 않고 `pending` 으로 저장해 AI 대기열에 올린다(`quality.material_for_ai`, 2026-12-31 — 공개가 아니라 AI 가 해설을 써야 공개된다). 이미 공개된 AI 해설 글은 규칙 초안이 기준에 못 미쳐도 덮지도, 보류로 세지도 않는다(`kept_ai`).
- **가공 순서**(`reason`): `new` 새 글 → `changed` AI 가 쓴 뒤 원문·첨부가 바뀐 글 → `upgrade` 규칙 해설만 있는 기존 공개 글.
  AI 도입 전에 공개된 글은 내리지 않고 `upgrade` 로 차례차례 다시 쓴다.
- **규칙**: `rules` 는 운영자 규칙(`edu_refine_rules` 현재 행, `/admin/rules`) — 부를 때마다 새로 읽으므로 고치면 양쪽에 바로 반영된다.
  `spec` 은 출력 모양(`ai_refine.SPEC`).
- **검사**: 규칙 가공과 같은 `quality.check`(headline·quick 칸 수·길이·HTML 금지). 못 미치면 `rejected` 에 이유가 남고 글은 비공개로 남는다.
- **충돌 방지**: 건마다 반영 직전에 DB 를 다시 읽어 `content_hash` 가 그대로일 때만 쓴다. 원문이 그대로면 나중에 쓴 쪽이 덮어쓴다(같은 묶음을 피클과 Claude 가 함께 맡지 않는다),
  그사이 원문이 바뀐 글은 `stale` 로 건너뛴다.
- **규칙 가공(refine.py)의 자리**: AI 가 읽는 초안(`items[].draft`)이다. 규칙 경로(`apply-refined`)는 글을 공개로 올리지 못하고,
  AI 가 쓴 해설(`guide.refined_by == "ai"`)을 덮어쓰지 않는다. AI 가 안 쓴 칸(서식 링크 `forms`·출처 `sources` 등)은 초안 값이 남는다.
  규칙 가공은 예전처럼 첨부 앞 8,000자(`models.RULE_CHARS`)만 본다 — 전문은 AI 가 읽는다.

## 원문 전문 · 조각 · 확인표

첨부에서 뽑은 글자는 **자르지 않고** `edu_programs.attachment_text` 에 저장한다(읽을 수 있는 첨부 전부 — 파일 12개,
파일당 300,000자, 합계 600,000자는 폭주 방지 상한일 뿐이다). AI 는 그 원문을 **끝까지 읽은 뒤** 해설을 쓴다.
화면 모양과 해설 칸은 그대로다 — 원문을 화면에 싣는 것이 아니라, 다 읽고 쓴 해설이 나간다.

- **원문이 무엇인가**: 첨부 전문(`attachment_text`). 첨부가 50자 미만이고 게시판 본문(`extra.body_text`)이 상투어를 걷고도 100자 이상이면 본문이 원문이다(`ai_refine.source_text`, 2026-12-13). 대기열·조각 받기·확인표 검사가 모두 같은 함수를 쓴다.
- **조각**: 대기열 항목에는 `attachment_text` 대신 `source`(요약)와 `source_parts`(조각)가 온다. 조각은 15,000자 이하로
  문단 경계에서 끊고(`source.split`), 이어 붙이면 원문과 같다.
  ```jsonc
  "source": {"chars": 118234, "parts": 8, "files": [{"name": "공고문.hwp", "chars": 90211, "ok": true}], "truncated": false},
  "source_parts": [{"n": 1, "receipt": "ab12…", "text": "…"}, {"n": 2, "receipt": "…", "text": "…"}]
  ```
  - 파일 경로(`ai-export`): 모든 조각에 `receipt`·`text` 가 들어 있다.
  - MCP(`refine_next`): 응답 앞에서부터 20,000자까지만 본문을 싣고 나머지는 `{"n": k}` 만 온다 — `refine_source(id, k)` 로 받는다.
    확인표는 본문과 함께만 나간다.
  - `source.files` 에 `ok: false` 인 파일(스캔본·용량 초과·내려받기 실패)은 읽지 못한 파일이다 — 그 내용을 지어내지 않는다.
- **확인표(`receipts`)**: 조각마다 붙은 `receipt` 를 읽은 순서대로 모아 결과 항목의 `receipts` 에 넣는다. 반영할 때 지금 DB 의
  전문으로 다시 계산한 확인표와 **개수·순서까지 같아야** 한다. 다르면 `rejected` 에 `원문을 끝까지 읽지 않음 (확인표 a/b)`.
  조각이 없는 글(첨부 본문 없음)과 `skipped` 항목은 확인표가 필요 없다.
- **예산**: 한 묶음은 원문 글자 합이 `budget_chars`(기본 300,000자)를 넘지 않게 담는다(긴 글은 1건만, 최소 1건). `limit` 은 건수 상한이다.
  `ai-export --budget-chars N`, MCP `refine_next(budget_chars=N)`, Actions 변수 `AI_BUDGET_CHARS` 로 줄이거나 늘린다.
  반영된 글은 DB 표시(`guide.refined_by`·해시)로 대기열에서 빠지므로 **언제 멈춰도 다음 묶음이 이어서 돈다**.
  `ai-apply.yml` 은 반영 뒤 다음 묶음을 바로 내보낸다.

## 전체 리필 — 나눠 돈다

이미 들어간 글은 옛 한도(8,000자·파일 2개, 저장 2,500자)로 잘려 있다. 한꺼번에 다시 하지 않고 두 단계가 매일 조금씩 돈다.

1. **원문 다시 채우기** — `python -m edu_data source-refill --limit 10 --budget 240`
   전문이 아닌 글(`attachment_meta` 에 `full: true` 가 없는 글 — `source.is_full`) 중 공개·대기 상태이고 마감 전인 글을
   대기(pending) 먼저, 조회수 많은 순으로 골라, 저장된 첨부 주소로 다시 받아 `attachment_text`·`attachment_meta`·`attachment_hash` 를
   갱신한다(게시판을 다시 읽지 않고, 수집과 같은 `enrich.enrich` 가 읽는다). `daily-collect.yml` 이 매일 10건씩 돌린다
   (`workflow_dispatch` 입력 `refill` 로 건수 조절). 결과: `filled`(전문이 됨) · `failed`(끝내 못 읽음) · `remaining`(남은 글) · `retry`(못 읽은 파일이 있어 다시 시도할 글).
   못 읽은 파일은 meta 에 `ok: false`·`warning`·`tries` 만 남기고 **3번(`source.REFILL_TRIES`)까지 다시 시도**한다 — 일시적인 내려받기
   실패 한 번으로 잘린 원문이 전문으로 굳지 않게. 3번째에도 못 읽으면 `full: true, ok: false` 로 남겨 그만둔다(있던 본문은 그대로 둔다).
   한 번 이상 실패한 글은 아직 시도 안 한 글 뒤에 선다. `--dry-run` 은 받아서 읽어 보기만 하고 DB 에 쓰지 않는다.
2. **AI 다시 쓰기** — 대기열 그 자체가 리필 계획이다. 이미 공개된 글(`changed`·`upgrade`)은 **전문이 채워진 뒤에만** 대기열에 오른다
   (잘린 원문으로 AI 를 돌리지 않는다). 새 글(`new`)은 그대로 오른다. 대기열 `counts.source_pending` 이 전문을 기다리는 공개 글 수다.

## 피클 쪽 절차

```bash
tools/queue/queue.sh pull      # .queue/pending_refine.json
# rules·spec 을 따라 .queue/refined_ready.json 작성 — id·content_hash 는 받은 값 그대로
tools/queue/queue.sh push      # 올리고 ai-apply.yml 을 깨운다
tools/queue/queue.sh result    # 반영·반려·건너뜀
tools/queue/queue.sh pull      # 반영이 끝나면 다음 묶음이 올라와 있다 — items 가 빌 때까지 되풀이
```

글 하나를 쓰는 순서(한 건씩 끝낸다):

1. `source_parts` 를 1번부터 **마지막 조각까지** 읽는다. 조각마다 자격·제외·금액·일정·서류·절차·주의를 메모한다.
2. 뒤 조각(별표·붙임·정정)이 앞과 다르면 뒤를 따른다.
3. 다 읽은 뒤 메모를 합쳐 해설 칸을 쓴다. 원문을 통째로 옮기지 않는다 — 표는 신청자에게 필요한 수치만. 칸·길이 한도는 그대로다.
4. 읽은 조각의 `receipt` 를 순서대로 `receipts` 에 넣는다. 하나라도 빠지면 그 글은 반영되지 않는다.

`refined_ready.json`:

```jsonc
{ "items":   [{ "id": "cbe_welfare:1569968", "content_hash": "…", "receipts": ["ab12…", "cd34…"], "summary": "(선택)",
                "guide": { "headline": "…", "quick": { … } } }],
  "skipped": [{ "id": "…", "content_hash": "…", "reason": "교직원 대상 글이 아님" }] }
```

## Claude(MCP) 쪽 설정

키가 있는 PC 에서 돈다(Claude Desktop `claude_desktop_config.json`).

```json
{ "mcpServers": { "edu-data": {
    "command": "python3", "args": ["-m", "edu_data", "mcp"],
    "env": { "PYTHONPATH": "<저장소>/pipeline/src", "SUPABASE_URL": "…", "SUPABASE_SERVICE_ROLE_KEY": "…" } } } }
```

`pip install -e "pipeline[mcp]"` 로 `mcp` 패키지를 먼저 깐다(수집·CI 에는 필요 없다).

## 손으로 확인

```bash
cd pipeline
PYTHONPATH=src python -m edu_data ai-export --limit 5 --budget-chars 100000 --out /tmp/q.json     # 키 필요
PYTHONPATH=src python -m edu_data source-refill --limit 3 --dry-run            # 키 필요 — 받아서 읽어 보기만
PYTHONPATH=src python -m edu_data ai-apply --in refined_ready.json --dry-run   # 키 필요 — DB 를 읽어 검사만, 쓰지 않는다
PYTHONPATH=src python -m unittest tests.test_ai_refine tests.test_full_source
```
