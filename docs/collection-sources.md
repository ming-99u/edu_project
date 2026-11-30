# 수집 소스

모두 **전자정부 표준프레임워크 기본 게시판**(`selectNttList.do` / `selectNttInfo.do`)입니다.
어댑터는 `pipeline/src/edu_data/sources/egov_board.py` 하나이고, 새 게시판은 `sources/__init__.py` 에
`BoardSource` 한 줄을 더하면 붙습니다.

검증일 **2026-11-30**, 방법: `PYTHONPATH=src python tools/verify_sources.py` — 목록 HTTP 200 → 상세 → 첨부 다운로드 → HWPX/PDF 텍스트 추출까지.

| 코드 | 교육청 | 게시판 | 주소 | 결과 |
|---|---|---|---|---|
| `cbe_welfare` | 충북 | 노사정책과 **맞춤형복지** | `https://cutis.cbe.go.kr/dept-23/na/ntt/selectNttList.do?bbsId=1654&mi=11230` | 10건 · 기간제·공무직 · 2026-03-31 · HWPX 8,000자 |
| `cbe_labor` | 충북 | 노사정책과 **자료실** (단체협약·노무) | `https://cutis.cbe.go.kr/dept-23/na/ntt/selectNttList.do?bbsId=1642&mi=11244` | 10건 · 기간제·공무직 · 2026-10-27 · PDF 8,001자 |
| `gew_welfare` | 경기 | 교직원복지센터 **자료실** | `https://www.gew.kr/gew/na/ntt/selectNttList.do?bbsId=6157&mi=10790` | 9건 · 맞춤형복지 · 2026-04-03 · PDF 6,530자 |
| `pen_welfare` | 부산 | 재정과 **맞춤형복지업무 자료실** | `https://www.pen.go.kr/dep14/na/ntt/selectNttList.do?bbsId=2571&mi=31225` | 10건 · 맞춤형복지 · 2026-02-10 · PDF 439자 |
| `pen_hr` | 부산 | 인사e-커뮤니티 **자료실(복무)** | `https://www.pen.go.kr/main/na/ntt/selectNttList.do?bbsId=2492&mi=31049` | 9건 · 복무·휴가 · 2026-09-21 · HWPX 1,748자 |
| `goegn_help` | 경기(구리남양주) | 교육공무직원도움방 **자료실** | `https://goegn.kr/goegn/na/ntt/selectNttList.do?bbsId=8355&mi=13514` | 10건 · 기간제·공무직 · 2026-10-21 · HWPX 8,001자 |
| `goe_press` | 경기 | 교육청 **보도자료** (제목 필터) | `https://www.goe.go.kr/goe/na/ntt/selectNttList.do?bbsId=1922&mi=10102` | 10건 중 제목 주제어 2건 · 제휴·생활 · HWPX 2,596자 |

결과: **7/7 성공**.

## 첨부 주소가 사이트마다 다른 점

| 사이트 | 원본 주소 | 처리 |
|---|---|---|
| 충북 cutis | `DEXT5UPLOAD.AddUploadedFile(..., '/upload/...hwpx')` | 원본 경로 그대로 |
| 경기 gew | `previewAjax('https://www.gew.kr/upload/...', '이름.pdf')` | 원본 경로 (fileKey 다운로드는 세션 필요 → 쓰지 않음) |
| 경기 goe·goegn | `previewAjax('https://...hwpx', '이름')` | 원본 경로 |
| 부산 pen | `RAONKUPLOAD.AddUploadedFile(..., '/upload/...hwpx')` | 원본 경로 |
| (공통) | `<a href="...nttFileDownload.do?fileKey=...">이름.hwp</a>` | 원본이 없을 때만 fallback |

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
