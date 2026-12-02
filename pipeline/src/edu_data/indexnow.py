"""IndexNow — 새로 올리거나 내용이 바뀐 주소를 검색 엔진에 알린다.

왜 필요한가
  교육청 게시판 글은 하루 한 번 수집·가공해 DB 에 들어간다. 사이트맵만 두면 검색 엔진이
  다시 읽어 갈 때까지(며칠~몇 주) 새 글이 검색에 없다. IndexNow 는 "이 주소가 새로 생겼다"를
  한 번에 알려 주는 표준(Bing·네이버·Yandex 등이 참여)이라, 수집이 끝난 자리에서 보내 두면
  다음 크롤링이 훨씬 빨리 온다. 구글은 IndexNow 에 참여하지 않는다(구글은 사이트맵·색인 요청).

지키는 것
  - 주소는 **우리 사이트의 공개 글**만 보낸다. 마감으로 내려간 글(expired)·초안은 보내지 않는다.
  - 열쇠(key)는 저장소에 두지 않는다 — 환경변수 `INDEXNOW_KEY` 로만 받는다.
    열쇠 파일(`https://<host>/<key>.txt`)은 web/public/<key>.txt 로 배포된다.
  - 실패해도 파이프라인을 멈추지 않는다. 검색 알림은 수집·반영의 부산물이지 조건이 아니다.
  - 한 번에 10,000건까지만 보낸다(IndexNow 규격). 하루 수집 분량은 수십 건이라 실제로는 닿지 않는다.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterable

INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow"
MAX_URLS = 10_000
KEY_PATTERN = re.compile(r"^[A-Za-z0-9-]{8,128}$")
USER_AGENT = "edu-data/0.2 (+https://edu.mmooaa.com)"


def is_key(value: str | None) -> bool:
    """IndexNow 열쇠 모양(8~128자 영숫자·하이픈)인가 — 아니면 보내지 않는다."""
    return bool(value) and bool(KEY_PATTERN.match(value or ""))


def program_urls(rows: Iterable[dict[str, Any]], site_url: str, *, limit: int = MAX_URLS) -> list[str]:
    """반영한 글 → 알릴 주소. 공개 글(published·open)이고 슬러그가 있는 것만, 중복 없이."""
    base = site_url.rstrip("/")
    seen: set[str] = set()
    out: list[str] = []
    for row in rows:
        slug = str(row.get("slug") or "").strip()
        if not slug:
            continue
        status = str(row.get("status") or "").strip().lower()
        # status 가 비어 있는 대기열 행은 programs.json 의 공개 규칙(program_to_row)을 지나온 값이라
        # 여전히 published/open 이다. 명시적으로 내려간 값만 뺀다.
        if status in ("expired", "closed", "draft", "deleted", "hidden"):
            continue
        url = f"{base}/post/{urllib.parse.quote(slug, safe='')}"
        if url in seen:
            continue
        seen.add(url)
        out.append(url)
        if len(out) >= limit:
            break
    return out


def build_payload(urls: list[str], *, host: str, key: str, key_location: str | None = None) -> dict[str, Any]:
    """IndexNow POST 본문 — host·key·keyLocation·urlList."""
    payload: dict[str, Any] = {
        "host": host,
        "key": key,
        "urlList": list(urls),
    }
    if key_location:
        payload["keyLocation"] = key_location
    return payload


def submit(
    urls: list[str],
    *,
    host: str,
    key: str,
    endpoint: str = INDEXNOW_ENDPOINT,
    key_location: str | None = None,
    timeout: float = 15,
) -> dict[str, Any]:
    """주소 목록을 보낸다. 실패해도 예외를 던지지 않고 결과만 돌려준다.

    반환: {submitted: 보낸 건수, status: HTTP 코드(없으면 0), ok: 200/202 여부, error: 사유}
    """
    if not urls:
        return {"submitted": 0, "status": -1, "ok": False, "error": "보낼 주소가 없습니다"}
    if not is_key(key):
        return {"submitted": 0, "status": -1, "ok": False, "error": "IndexNow 열쇠 모양이 아닙니다"}
    payload = build_payload(urls, host=host, key=key, key_location=key_location)
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": USER_AGENT},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            body = response.read(200).decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as error:
        # 400·403 은 열쇠 파일이 아직 배포되지 않았거나 host 가 다를 때 난다 — 다음 실행에서 다시 시도한다
        return {"submitted": len(urls), "status": error.code, "ok": False, "error": f"HTTP {error.code}"}
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return {"submitted": len(urls), "status": 0, "ok": False, "error": type(error).__name__}
    return {"submitted": len(urls), "status": status, "ok": status in (200, 202), "error": "" if status in (200, 202) else body[:200]}
