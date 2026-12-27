# 수집 소스

교육청 게시판은 **CMS 가 세 가지**입니다. 어댑터도 셋입니다.

| CMS | 주소 모양 | 어댑터 | 쓰는 곳 |
|---|---|---|---|
| 전자정부 표준프레임워크 | `selectNttList.do` / `selectNttInfo.do` | `sources/egov_board.py` | 충북·경기·부산·경기 교육지원청 |
| 오픈웍스 | `BD_selectBbsList.do` / `BD_selectBbs.do` | `sources/openworks.py` | 경남교육청, 서울교육청 부서 홈페이지 |
| 전북 자체 CMS | `/board/list.jbe` / `/board/view.jbe` | `sources/jbe.py` | — (2026-12-27 `jbe_budget` 은퇴 후 쓰는 소스 없음, 어댑터만 유지) |

새 게시판은 `sources/__init__.py` 에 그 CMS 에 맞는 항목 한 줄을 더하면 붙습니다.

검증일 **2026-11-30**(전자정부 7곳) · **2026-12-02**(경남·서울·전북), 방법:
`PYTHONPATH=src python tools/verify_sources.py` — 목록 HTTP 200 → 상세 → 첨부 다운로드 → HWPX/PDF 텍스트 추출까지.

| 코드 | 교육청 | 게시판 | 주소 | 결과 |
|---|---|---|---|---|
| `cbe_welfare` | 충북 | 노사정책과 **맞춤형복지** | `https://cutis.cbe.go.kr/dept-23/na/ntt/selectNttList.do?bbsId=1654&mi=11230` | 10건 · 기간제·공무직 · 2026-03-31 · HWPX 8,000자 |
| `cbe_labor` | 충북 | 노사정책과 **자료실** (단체협약·노무) | `https://cutis.cbe.go.kr/dept-23/na/ntt/selectNttList.do?bbsId=1642&mi=11244` | 10건 · 기간제·공무직 · 2026-10-27 · PDF 8,001자 |
| `gew_welfare` | 경기 | 교직원복지센터 **자료실** | `https://www.gew.kr/gew/na/ntt/selectNttList.do?bbsId=6157&mi=10790` | 9건 · 맞춤형복지 · 2026-04-03 · PDF 6,530자 |
| `pen_welfare` | 부산 | 재정과 **맞춤형복지업무 자료실** | `https://www.pen.go.kr/dep14/na/ntt/selectNttList.do?bbsId=2571&mi=31225` | 10건 · 맞춤형복지 · 2026-02-10 · PDF 439자 |
| `pen_hr` | 부산 | 인사e-커뮤니티 **자료실(복무)** | `https://www.pen.go.kr/main/na/ntt/selectNttList.do?bbsId=2492&mi=31049` | 9건 · 복무·휴가 · 2026-09-21 · HWPX 1,748자 |
| `goegn_help` | 경기(구리남양주) | 교육공무직원도움방 **자료실** | `https://goegn.kr/goegn/na/ntt/selectNttList.do?bbsId=8355&mi=13514` | 10건 · 기간제·공무직 · 2026-10-21 · HWPX 8,001자 |
| ~~`goe_press`~~ | 경기 | 교육청 **보도자료** — 2026-12-04 제외 | `https://www.goe.go.kr/goe/na/ntt/selectNttList.do?bbsId=1922&mi=10102` | 최신 10건이 학교 행사 기사(작가반 출판 기념회·축제 성료)라 교직원 자료가 아니었다. 경기는 `gew_welfare`가 맡는다 |

### 2026-12-02 추가 (CMS별)

| 코드 | 교육청 | 게시판 | 주소 | 검증 결과 |
|---|---|---|---|---|
| `gne_biz` | 경남 | 알림마당 **업무자료실** | `https://www.gne.go.kr/user/bbs/BD_selectBbsList.do?q_bbsSn=1464` | 10건 · HWPX/PDF · 제목 주제어 필터 |
| `sen_welfare` | 서울 | 노사협력담당관 **맞춤형 복지제도 운영** | `https://buseo.sen.go.kr/buseo/bu08/user/bbs/BD_selectBbsList.do?q_bbsSn=1233` | 10건 · HWP 14,828자 |
| ~~`jbe_budget`~~ | 전북 | 재무과 **부서자료실** — 2026-12-27 은퇴 | `https://www.jbe.go.kr/office/board/list.jbe?boardId=BBS_0000191&menuCd=DOM_000000717003000000` | 10건 · HWPX · 세션 쿠키 필요 → 12월 내내 21일 연속 연결 끊김(RemoteDisconnected)·성공 기록 없음이라 은퇴. 공개 글 1건(jbe-budget-1140057)은 보존 |

결과: 전자정부 **7/7**, 추가 **3/3** 성공 (총 10개 소스 · 6개 교육청).

### 2026-12-04 추가

| 코드 | 교육청 | 게시판 | 주소 | 검증 결과 |
|---|---|---|---|---|
| `ice_labor` | 인천 | 노사협력과 **자료실** | `https://ice.go.kr/ice/na/ntt/selectNttList.do?bbsId=2084&mi=12306` | 10건 · 기간제·공무직 · PDF 40,001자 · 제목 주제어 필터 |

- 보도자료(`goe_press`)는 제외했다. 게시판 최신 10건이 학교 행사 소식이었고, 제목 주제어를 걸어도 '축제·수상'이 섞여 들어왔다.
- 다른 게시판에 섞여 올라오는 행사 글은 `src/edu_data/noise.py`가 제목으로 거른다(`성료`·`축제`·`수상`·`개최` …).
- 남은 교육청(대전·대구·광주·울산·세종·충남·전남·강원·경북)은 전자정부 표준 게시판이 아니다
  (대구 `/dep/ad/lw/…`, 강원 `/main/bbs/list.do?key=…`, 충남 flexer 등). 어댑터를 하나씩 더 만들어야 해서 다음 작업으로 남긴다.

### 2026-12-06 추가 — 공고형 소스(접수 마감일이 있는 게시판)

기존 12곳은 모두 `자료실(지침)` 이라 `/open`(7일 안 마감)에 뜰 글이 0건이었다.
채용 공고는 본문에 `접수기간`·`원서접수` 가 적혀 마감일이 만들어진다.

| 코드 | 교육청 | 게시판 | 주소 | 검증 결과 |
|---|---|---|---|---|
| `pen_job` | 부산 | **학교인력채용** | `https://www.pen.go.kr/main/na/ntt/selectNttList.do?bbsId=2364&mi=30367` | 10건 · 8/10 접수기간 있음 · HWPX 3,426자 · **✓** |
| `gne_job` | 경남 | **교육공무직원 채용시험** | `https://www.gne.go.kr/user/bbs/BD_selectBbsList.do?q_bbsSn=1254` | 10건 · 시행계획 공고에 접수기간 · PDF 6,291자 · **✓** |

- 두 곳 다 `tools/verify_sources.py pen_job gne_job` 로 목록 200 → 상세 → 첨부 추출까지 확인했다(2/2 성공).
- 경남 채용시험 게시판은 **부서 필터(`q_clsfNo`·`q_lwrkCdId`)를 보내면 0건**이 된다(다른 부서 게시판). `list_params=()` 로 연다.
- 기간 파싱도 같이 고쳤다 — `2026년 12월 4일(금)~ 2026년 12월 9일(수)`, `2026.12.8.(화) 10:00~ 12.12.(토)`
  처럼 한국어 날짜·요일·시각이 섞인 표기를 못 읽어 마감일이 비던 글들이 있었다(`normalize._PERIOD`·`_DEADLINE`).
- **공고문 연도 오기 (2026-12-19)**: 장평중 공고문이 해를 2027로 적어 마감일이 2027-12-22(D-368)로 저장됐다.
  게시일보다 1년 이상 뒤 날짜는 오기 후보로 보고, 같은 문서의 요일 표기(`12.23(수)`)와 대조해 1년 앞당긴다
  (`normalize._correct_typo_year`). 요일로 확인하지 못하면 날짜는 그대로 두고 `extra.date_suspect=true` 를 남긴다.
- **교육연수원 연수과정**은 붙이지 못했다: 인천·울산·서울·경기 연수원은 한 업체 화면(`eduCourseList.do`·
  `atnlcAplyListView.do`)을 쓰는데 목록을 JS(XHR)로 그리고, 인천(`edu.ueti.or.kr`)은 자동 접속을 WAF 가 차단한다
  (첫 응답이 "접속이 차단되었습니다" 안내 페이지). 목록 API 주소를 찾고 WAF 를 피하는 별도 작업이 필요하다.

### 전북 재무과(`jbe_budget`) — 2026-12-06 상태 → 2026-12-27 은퇴

`www.jbe.go.kr` 는 **TLS 핸드셰이크까지 받고 요청을 보내면 응답 없이 연결을 끊는다**. 이 작업 환경·
한국에 있는 Chrome 브라우저·`r.jina.ai` 어디서나 `ERR_EMPTY_RESPONSE` 라, 헤더·재시도로는 풀리지 않는다
(해외·클라우드 IP 차단으로 보인다 — 2026-12-19 curl 로 HTTP/1.0·HTTP/2·TLS1.2 를 모두 시도해도 연결이 끊겼다).
그래서 한동안은 소스는 그대로 두고(기존 공개 글 유지),
① 실패 사유가 로그에 남게 `http.get_text` 가 `RemoteDisconnected` 를 "서버가 연결을 끊었습니다"로 감싸,
② 타임아웃 20초·재시도 2회(총 3번 시도, 예전 45초×최대 4번)로 줄여 실패해도 수집을 1분 안쪽으로 묶었다(2026-12-19),
③ 대체 전북 게시판은 같은 도메인이라 접근이 같아 보류했다. 전북 자료는 관리자가 브라우저로 직접 볼 수 있다.

**2026-12-27 은퇴**: 그 뒤로도 21일 연속 실패(`edu_source_status.consecutive_failures=21`, 마지막 성공 없음)가
이어져 레지스트리에서 뺐다. 매일 아침 수집이 이 한 곳에서 1분 가까이 붙들리던 것과 `/llms.txt`·`/admin`·
`/api/stats` 상태 줄의 "연속 21일 실패"도 함께 사라진다(출처 12곳 중 12곳 정상 수집).
사용자 결정("기존 건만 유지하고 나머지는 은퇴")에 따라 이미 공개된 글 1건(`jbe_budget:1140057`,
"2026년도 공무원 주택임차비 지원 계획")은 그대로 보존한다 — `pipeline.RETIRE_PRESERVE_IDS` 에 올려
`retire_orphan_sources` 가 내리지 않는다(jbe_budget 글은 이 1건뿐이라 이 글 말고 내려갈 글은 없다).
DB 에 남은 상태 행은 `pipeline/tools/fix_1227_edu_retire_jbe_budget.sql` (멱등, `edu_source_status` 행 삭제만 — `edu_programs` 는 건드리지 않는다)을 운영자가 SQL Editor 에서 실행해 정리한다.
전북 CMS 어댑터(`sources/jbe.py`)는 다른 전북 게시판이 열리면 쓰려고 남긴다.

### 붙이지 못한 교육청 (2026-12-02 확인)

| 교육청 | 막힌 이유 | 다시 볼 때 |
|---|---|---|
| 인천 | `www.ice.go.kr` 홈 403 · 부서 게시판이 ASP(`*.asp`) 개별 화면 | `edus.ice.go.kr` 학교지원서비스 검색이나 강화·동부교육지원청 ASP 게시판 — 어댑터 하나 더 필요 |
| 대전 | `boardCnts/list.do` 가 JS 로 목록을 그린다(첫 응답 1.5KB) | 목록 API(XHR) 주소를 찾아야 함 |
| 대구 | 본문이 `cm/cntnts/cntntsView.do` 정적 페이지, 게시판이 부서별로 흩어짐 | 부서 게시판 URL 을 먼저 찾아야 함 |
| 강원 | `www.gwe.go.kr` 연결 실패(응답 없음) | 주소·방화벽 확인 |
| 서울(교육청 전체) | `sen.go.kr` 첫 화면이 NetFunnel 대기열을 거친다 | 부서 홈페이지(`buseo.sen.go.kr`)처럼 대기열 없는 곳만 — 이번에 `sen_welfare` 로 붙였다 |

차단·불안정한 곳은 넣지 않았습니다. 넣으면 매일 수집이 실패로 빨개지고, 실패한 소스가 다른 소스 수집을 가립니다.

## 첨부 주소가 사이트마다 다른 점

## 첨부 주소가 사이트마다 다른 점

| 사이트 | 원본 주소 | 처리 |
|---|---|---|
| 충북 cutis | `DEXT5UPLOAD.AddUploadedFile(..., '/upload/...hwpx')` | 원본 경로 그대로 |
| 경기 gew | `previewAjax('https://www.gew.kr/upload/...', '이름.pdf')` | 원본 경로 (fileKey 다운로드는 세션 필요 → 쓰지 않음) |
| 경기 goe·goegn | `previewAjax('https://...hwpx', '이름')` | 원본 경로 |
| 부산 pen | `RAONKUPLOAD.AddUploadedFile(..., '/upload/...hwpx')` | 원본 경로 |
| (공통) | `<a href="...nttFileDownload.do?fileKey=...">이름.hwp</a>` | 원본이 없을 때만 fallback |

전북 CMS 는 첨부 링크의 `token` 과 **세션 쿠키**가 함께 맞아야 파일이 옵니다(쿠키 없이 받으면
`다운로드 시간이 초과…` HTML). `http.py` 가 프로세스 안에서 쿠키를 유지하고 `attachments.py` 가 같은
opener 로 내려받습니다 — 쿠키는 저장·전송(payload)하지 않습니다.

`attachments.py` 는 확장자가 아니라 **파일 앞 바이트**로 형식을 판별합니다(우편번호 HWPML 포함).
빈 서식명(`첨부파일없음.hwp`)은 `guide.forms` 에서 뺍니다.

## 소스 늘리기

```python
# pipeline/src/edu_data/sources/__init__.py
"jne_welfare": BoardSource(
    code="jne_welfare",
    label="전라남도교육청 ○○과 자료실",
    base_url="https://www.jne.go.kr",
    list_path="/jne/na/ntt/selectNttList.do",
    bbs_id="0000",
    mi="00000",
    org="전라남도교육청",
    region="전남",
    default_category="맞춤형복지",
),
```

붙인 뒤 반드시:

```bash
PYTHONPATH=src python tools/verify_sources.py jne_welfare
```

실패하면 `bbsId`·`mi`·`list_path` 가 게시판 주소와 같은지 확인합니다 (목록 주소의 쿼리를 그대로 옮겨 적으면 됩니다).

## 소스 은퇴 — 기존 글까지 같이 내리기 (2026-12-05)

`sources/__init__.py` 에서 소스를 지우는 것이 곧 **은퇴**입니다. 그 소스로 이미 공개된 글은
다음 반영(`apply-refined`, 매일 06:40 수집의 마지막 단계) 때 `status='retired'` 로 내려가
홈·`/open`·`/latest`·검색·사이트맵에서 빠지고 상세 주소는 404 가 됩니다. 행은 지우지 않으므로
레지스트리에 되살리면 그대로 돌아옵니다(다음 반영에서 status 를 다시 published 로 올리는 일은
없으니, 되살릴 때는 DB 도 같이 고쳐야 합니다).

판단 기준은 **소스 레지스트리**이지 '오늘 수집 0건'이 아닙니다. 게시판이 잠깐 죽어 0건인 날
기존 글이 내려가면 안 되므로, 소스를 잠시 빼고 싶을 때는 항목을 지우지 말고 그대로 두세요.

```bash
cd pipeline
PYTHONPATH=src python -m edu_data retire-sources --dry-run   # 어떤 소스의 몇 건이 내려가는지
PYTHONPATH=src python -m edu_data retire-sources             # 실제로 내린다(retired)
```

안전 가드 두 가지 — ① 활성 소스가 5개 미만이면 레지스트리가 고장 난 것으로 보고 건너뜁니다.
② 보이는 글의 절반을 넘고 5건 넘게 한꺼번에 내려가면 사람이 한 번 보게 건너뜁니다
(`--force` 로 실행). 첫 적용 사례는 보도자료 1건(`/post/goe-press-2383555`), 두 번째는 전북 재무과
(`jbe_budget`, 2026-12-27 은퇴)입니다. 다만 jbe_budget 은 사용자 결정("기존 건만 유지하고 나머지는 은퇴")으로
그 소스의 기존 공개 글 1건(`/post/jbe-budget-1140057`)을 `pipeline.RETIRE_PRESERVE_IDS` 에 올려 **보존**합니다 —
은퇴한 소스라도 보존 목록에 있는 글은 내리지 않습니다.

소스를 은퇴하면 `edu_source_status` 의 그 소스 상태 행도 화면에서 빠져야 합니다. 웹은 `ACTIVE_SOURCES`
(`web/lib/program-contact.ts`, 레지스트리와 테스트로 대조)에 있는 소스의 상태 행만 보여 주고, DB 행은
`pipeline/tools/fix_1227_edu_retire_jbe_budget.sql` 처럼 `delete from edu_source_status where source=…`
SQL 로 정리합니다(글은 건드리지 않습니다).
