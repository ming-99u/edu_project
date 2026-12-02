# 현장 후기·신청 팁 (블로그 수집 → 1인칭 각색)

교직원은 공고문보다 **먼저 해 본 사람의 말**을 찾는다. 교원모아는 공개 블로그·커뮤니티에서 교직원이 직접
쓴 경험을 읽고, **출처·"블로그 요약" 티가 나지 않는 1인칭 실무 팁**으로 다시 써서 공고와 게시판에 붙인다.

- 코드: `pipeline/src/edu_data/reviews.py`
- 표: `pipeline/sql/003_program_reviews.sql` (`edu_program_reviews` + 공개 view `edu_program_reviews_public`)
- 화면: `web/lib/reviews.ts`, `web/components/FieldTips.tsx` — 공고 상세의 **현장 후기·신청 팁**, `/community` 의 같은 이름 칸

## 1. 흐름

```
주제 7종 (맞춤형복지 점수·단체보험·장기재직휴가·학습휴가·연가·육아시간·기간제교원)
   → 네이버 블로그 검색 (검색어 3개/주제)
   → 글을 실제로 열어 본문 읽기 (모바일 주소)
   → 거르기: 협찬·광고, 2년 넘은 글, 공식/언론 사이트, 본문 200자 미만, 주제 무관, 같은 작성자
   → 경험 문장 고르기 (신청·제출·결재·청구·받았·걸렸 … / 규정·안내 문장은 뺀다)
   → 말투 3종(해요체·반말·음슴체) 중 하나로 다시 쓰기 + 서로 다른 도입 문장
   → validate_tip: 블로그·요약·출처·링크·이모지 금지, 60~800자, 1인칭, 원문 문장 그대로 옮기기 금지
   → edu_upsert_review (source_key = 원문 주소 sha1 앞 16자, 멱등)
```

## 2. 실행

```bash
# 후보 수집 + 규칙 각색 (네이버 키 필요)
PYTHONPATH=src python -m edu_data reviews --programs data/programs.json --limit 2 --out data/reviews.json

# AI 가 다시 쓴 글을 검증만 해서 반영 파일로
PYTHONPATH=src python -m edu_data reviews-rewrite --in data/ai_tips.json --out data/review_tips.json

# DB 반영 (003 필요) — 검증에 떨어진 글은 넣지 않는다
PYTHONPATH=src python -m edu_data reviews-apply --in data/review_tips.json
PYTHONPATH=src python -m edu_data reviews-apply --in data/review_tips.json --dry-run
```

키: `NAVER_SEARCH_CLIENT_ID` / `NAVER_SEARCH_CLIENT_SECRET` — **NAVER API HUB**(네이버클라우드 콘솔 →
Application Services → NAVER API HUB → Application 등록)의 Client ID / Secret. developers.naver.com 의
네이버 로그인 키로는 호출되지 않는다. 키가 없으면 `reviews` 는 안내만 남기고 빈 결과로 끝난다
(수집·가공은 계속된다). 매일 06:40 `daily-collect.yml` 의 마지막 단계에서 이 명령이 돈다.

## 3. AI 2차 가공이 맡는 일

규칙 각색은 **깨진 한국어를 내보내지 않는 것**이 목표다(모르는 어미는 문장을 버린다). 문장을 더 자연스럽게
다듬는 일은 AI 2차 가공(스케줄 작업)이 한다. AI 는 `reviews` 가 남긴 후보(`text`)를 읽고 아래 모양으로
`ai_tips.json` 을 쓴 뒤 `reviews-rewrite` → `reviews-apply` 로 넣는다.

```json
{"by_topic": {"welfare-points": [{"title": "원문 제목", "url": "https://m.blog.naver.com/...", "text": "글 본문"}]}}
```

쓸 때 지킬 것 (규칙과 같다):

- **원문 문장을 옮겨 적지 않는다** — 겪은 일(순서·걸린 기간·낸 서류·막힌 점·결과)만 빼거나 보태지 않고 다시 쓴다.
- 말투는 한 글 안에서 섞지 않는다. 서로 다른 사람이 쓴 것처럼 도입·문장 길이를 달리한다.
- 금액·자격·기한은 후기에서 단정하지 않는다(공고 원문 확인으로 안내).
- 블로그·요약·출처·링크·이모지·"알려드릴게요" 같은 말을 넣지 않는다.
- 한 원문은 한 번만 — `source_key` 가 같으면 덮어쓴다.

## 4. 화면에 싣는 것 / 싣지 않는 것

| 싣는다 | 싣지 않는다 |
|---|---|
| 제목 한 줄 + 1인칭 본문 | 원문 주소·사이트 이름·작성자 |
| 주제 배지(맞춤형복지 점수·단체보험 …) | "블로그 요약", "출처", "퍼왔어요" 같은 말 |
| "공개된 교직원 글을 읽고 다시 쓴 팁" 한 줄 안내 | 금액·자격을 단정하는 문장 |

원문 출처는 `edu_program_reviews.source_*` 에만 남기고, 웹은 공개 view(`edu_program_reviews_public`)로
출처 칸을 뺀 값만 읽는다. 003 을 실행하지 않은 DB 에서는 `lib/reviews.ts` 가 빈 목록을 돌려주고
화면에 이 칸이 뜨지 않는다(500 없음).
