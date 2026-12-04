# 수집 소스

교육청 게시판은 **CMS 가 세 가지**입니다. 어댑터도 셋입니다.

| CMS | 주소 모양 | 어댑터 | 쓰는 곳 |
|---|---|---|---|
| 전자정부 표준프레임워크 | `selectNttList.do` / `selectNttInfo.do` | `sources/egov_board.py` | 충북·경기·부산·경기 교육지원청 |
| 오픈웍스 | `BD_selectBbsList.do` / `BD_selectBbs.do` | `sources/openworks.py` | 경남교육청, 서울교육청 부서 홈페이지 |
| 전북 자체 CMS | `/board/list.jbe` / `/board/view.jbe` | `sources/jbe.py` | 전북교육청 |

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
| `jbe_budget` | 전북 | 재무과 **부서자료실** | `https://www.jbe.go.kr/office/board/list.jbe?boardId=BBS_0000191&menuCd=DOM_000000717003000000` | 10건 · HWPX · 세션 쿠키 필요 |

결과: 전자정부 **7/7**, 추가 **3/3** 성공 (총 10개 소스 · 6개 교육청).

### 2026-12-04 추가

| 코드 | 교육청 | 게시판 | 주소 | 검증 결과 |
|---|---|---|---|---|
| `ice_labor` | 인천 | 노사협력과 **자료실** | `https://ice.go.kr/ice/na/ntt/selectNttList.do?bbsId=2084&mi=12306` | 10건 · 기간제·공무직 · PDF 40,001자 · 제목 주제어 필터 |

- 보도자료(`goe_press`)는 제외했다. 게시판 최신 10건이 학교 행사 소식이었고, 제목 주제어를 걸어도 '축제·수상'이 섞여 들어왔다.
- 다른 게시판에 섞여 올라오는 행사 글은 `src/edu_data/noise.py`가 제목으로 거른다(`성료`·`축제`·`수상`·`개최` …).
- 남은 교육청(대전·대구·광주·울산·세종·충남·전남·강원·경북)은 전자정부 표준 게시판이 아니다
  (대구 `/dep/ad/lw/…`, 강원 `/main/bbs/list.do?key=…`, 충남 flexer 등). 어댑터를 하나씩 더 만들어야 해서 다음 작업으로 남긴다.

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
