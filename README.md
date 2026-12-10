# 교원모아 (edu_project)

교직원·교육청 복지·복무·수당 정보 사이트 **교원모아**의 MVP 입니다.
시·도교육청 게시판에 흩어진 교직원 자료를 모아 **분야 6종 · 교육청 17곳 + 전국**으로 정리하고,
상세 화면에서 원문·첨부 서식·요약(대상·기간·서류)을 함께 보여 줍니다.

- 서비스 이름: **교원모아** (로고 심볼 `교`)
- 도메인 기본값: `https://edu.mmooaa.com` (`NEXT_PUBLIC_URL` 하나로 교체)
- 공식 교육청 사이트가 아닙니다. 자료의 출처는 각 교육청 원문입니다.

## 무엇이 들어 있나

| 화면 | 주소 | 내용 |
|---|---|---|
| 홈 | `/` | 분야 6탭 · 교육청 지도/선택 · 검색 · 최신순/마감순 · 이번 주 새 자료 |
| 새 소식 | `/latest` | 최근 7일 새 자료와 7일 안에 신청이 끝나는 자료 |
| 분야 | `/category/[slug]` | 맞춤형복지 · 복무·휴가 · 수당·급여 · 연수·자격 · 기간제·공무직 · 제휴·생활 |
| 교육청 | `/region/[sido]` | 17개 시·도교육청 (전국 공통 자료는 지역을 골라도 함께) |
| 자료 상세 | `/post/[slug]` | 요약·대상·기간·서류·문의, **실무 체크포인트**(결재선·단계·서류·NEIS 경로), 첨부 서식 다운로드 안내(`/post/[slug]/download`) |
| 시즌 타임라인 | `/timeline` | 승급·정근수당·명절휴가비·청구 마감 — 근거가 확인된 공식 일정만 |
| 계산기 | `/calculator` | 연가 일수(`/calculator/leave`) · 육아시간(`/calculator/childcare-time`) · 맞춤형복지 점수(`/calculator/welfare`) — 주소 파라미터로 조건 프리필·공유, 기준표를 초기 HTML 로 |
| 비교 | `/compare` | 교육청별 복지 점수(`welfare-score`) · 정규 vs 기간제(`regular-vs-fixed-term`) · 연가 vs 병가(`leave-vs-sick-leave`) — 표·FAQ 구조화 데이터 |
| 실무 팁·공유 | `/community` | 회원 실무 팁·공유(전체 공개) + 공고에 붙은 **현장 후기·신청 팁**, 건의·제보는 작성자·관리자만 |
| 찜 | `/mypage` | 로그인 계정 또는 브라우저에 저장 |
| 운영자 | `/admin`, `/admin/analytics` | 수집·가공 상태, 애드센스 수익 지표 |
| 정책 | `/about` `/contact` `/terms` `/privacy` | `/about` 에는 수집·갱신 파이프라인 설명을 넣지 않는다 |

## 구조

```
edu_project/
├── web/                 Next.js 16 (App Router) + Astryx + Tailwind v4
│   ├── app/             화면·API·sitemap·robots·llms.txt·rss
│   ├── components/      카드·게시판·광고·지역 지도 …
│   ├── lib/             db·site·regions·seo·community·practice·calc-*·season …
│   ├── data/            programs.sample.json (수집 스냅샷 예시 20건) · season-events.ts (시즌 일정 시드)
│   └── tests/           node 단위 테스트 19종
├── pipeline/            Python 수집·첨부 추출·2차 가공
│   ├── src/edu_data/
│   │   ├── sources/egov_board.py   전자정부 표준프레임워크 게시판 공통 어댑터
│   │   ├── sources/openworks.py    오픈웍스 게시판(경남·서울 부서 홈페이지)
│   │   ├── sources/jbe.py          전북 자체 CMS(/board/list.jbe)
│   │   ├── sources/__init__.py     실제 검증한 게시판 13곳 설정(지침 11 + 채용 공고 2)
│   │   ├── plain.py                공문체 → 교직원 말투(제목·요약)
│   │   ├── reviews.py              블로그 후기 수집 → 1인칭 각색·검증
│   │   ├── attachments.py          HWP5 / HWPX / HWPML / PDF 텍스트 추출
│   │   ├── hwp5.py                 HWP5 레코드 파서 (표를 행 단위로)
│   │   ├── enrich.py               첨부 내려받기 가드 + 추출
│   │   ├── refine.py               요약·대상·기간·서류·서식(guide) + 실무 체크포인트(guide.practice)
│   │   ├── pipeline.py             collect → pending → refine → apply
│   │   └── indexnow.py             새·바뀐 주소를 검색 엔진에 알림(apply-refined 끝)
│   ├── data/practice_seed.json     사람이 원문을 확인한 실무 절차 시드
│   ├── sql/001_edu_schema.sql      Supabase 스키마 + RLS + RPC
│   ├── sql/002_community.sql       게시판 테이블
│   ├── sql/003_program_reviews.sql 현장 후기·신청 팁(공개 view + RPC)
│   ├── tests/                      unittest 36개 (네트워크 없이)
│   └── tools/verify_sources.py     실제 게시판 7곳 라이브 점검
└── docs/
    ├── setup.md                    처음 설정 순서
    ├── collection-sources.md       수집 소스 표 (검증일·결과)
    ├── compare.md                  비교 페이지의 숫자·근거 출처
    └── workflows/                  GitHub Actions 초안 + 웹에서 옮기는 방법
```

## 빠르게 확인

```bash
# 웹
cd web
npm install
npx tsc --noEmit && npm run lint && npm test

# 파이프라인
cd ../pipeline
pip install pypdf olefile
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m edu_data sources          # 등록된 게시판 보기
PYTHONPATH=src python tools/verify_sources.py      # 실제 200 OK·첨부 추출 점검(13곳)
PYTHONPATH=src python -m edu_data reviews --limit 2 --out data/reviews.json   # 후기·팁(네이버 키 필요)
PYTHONPATH=src python -m edu_data collect --source cbe_welfare --pages 1 --limit 3 --attachments 1 --out data/programs.json
```

## 데이터 흐름

```
교육청 게시판(selectNttList/selectNttInfo)
   → 글 목록·본문·첨부 URL
   → HWPX/HWP/PDF 텍스트 추출 (attachments.py) — 읽을 수 있는 첨부 전부, 자르지 않고 저장(전문)
   → 1차: 분류(6종)·교육청(17+전국)·날짜·상태
   → 2차: guide — 누가/얼마/언제/어디서, 확인 목록, 준비서류, 놓치기 쉬운 점, 서식,
           실무 절차(practice: 결재선·단계·근거 인용) — 첨부 전문의 ①②③·⇨ 주변(practice_text)에서 추출
   → Supabase edu_programs (edu_upsert_program / edu_apply_refined) — 복지모아와 같은 프로젝트, 테이블은 전부 `edu_` 접두사
     (새 글은 비공개 `pending` — 위 2차는 AI 가 읽는 초안이다)
   → AI 2차 가공: 피클(대기열 JSON)·Claude(MCP)가 같은 함수(ai_refine.py)로 해설을 쓰고, 검사를 통과한 글만 공개
     (원문 전문을 조각으로 나눠 끝까지 읽은 뒤 쓴다 — 조각 확인표·글자 수 예산·나눠 도는 리필: docs/ai-refine.md)
   → 블로그 후기(reviews.py): 검색 → 글 읽기 → 1인칭 각색 → edu_program_reviews (공개 view 로만 화면에)
   → web (목록·상세·사이트맵·llms.txt)
```

## 문서

- [처음 설정](docs/setup.md)
- [수집 소스](docs/collection-sources.md)
- [AI 2차 가공 — 피클·Claude(MCP) 공통](docs/ai-refine.md)
- [워크플로 옮기기](docs/workflows/README.md)

## 라이선스·주의

- 자료의 저작권은 각 교육청에 있습니다. 교원모아는 **요약·링크·서식 위치**만 제공하고 원문을 통째로 옮기지 않습니다.
- 복지점수 배정·지급, 자격 판단은 소속 교육청·기관의 몫입니다.
