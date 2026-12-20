"""HTTP 호출 — 표준 라이브러리만 쓴다(설치 없이 테스트가 돌게).

* 타임아웃 기본 30초, 5xx·타임아웃은 2회까지 재시도(지수 백오프)
* 교육청 게시판은 Referer·Accept-Language 를 보는 곳이 있어 headers 로 넘길 수 있다
* 인증키가 들어간 URL 은 예외 메시지에서 가린다 — 로그에 키가 남지 않게
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from http.client import HTTPException, RemoteDisconnected
from http.cookiejar import CookieJar
from typing import Any

USER_AGENT = "edu-data/0.1 (+https://edu.mmooaa.com)"
REDACT_KEYS = ("crtfcKey", "serviceKey", "auth", "key")

DEFAULT_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}

# 게시판 세션 쿠키를 한 프로세스 안에서 나눠 쓴다 — 전북 CMS는 목록·상세에서 받은 JSESSIONID 가 있어야
# 첨부 다운로드 토큰이 살아 있다(2026-12-02 확인: 쿠키 없이 받으면 "다운로드 시간이 초과" HTML).
# 쿠키는 메모리에만 있고 저장·전송(payload)되지 않는다.
_COOKIES = CookieJar()
_OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_COOKIES))


def open_request(request: urllib.request.Request, *, timeout: float = 30):
    """쿠키를 유지하는 opener — http·attachments 가 같은 세션을 쓰도록 여기 하나만 둔다."""
    return _OPENER.open(request, timeout=timeout)


class ApiError(RuntimeError):
    pass


class BlockedError(ApiError):
    """게시판이 막힌 응답을 돌려준 경우 — 0건으로 조용히 넘기지 않고 source_status='blocked' 로 남긴다.

    2026-12-20: 인천 ice_labor 가 해외 러너에서 77바이트 메타 리프레시만 반환해 0건 '성공'으로
    처리됐다. 한국 출구에서는 같은 주소가 198KB 정상 HTML 이다 — 해외 IP 차단으로 보인다.
    """


def _redact(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    safe = [(k, "***" if k in REDACT_KEYS else v) for k, v in query]
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(safe), ""))


def build_url(url: str, params: dict[str, Any] | None = None) -> str:
    if not params:
        return url
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None}, doseq=True)
    return f"{url}{'&' if '?' in url else '?'}{query}"


def get_text(
    url: str,
    params: dict[str, Any] | None = None,
    *,
    timeout: float = 30,
    retries: int = 2,
    headers: dict[str, str] | None = None,
    pause: float = 0.0,
) -> str:
    """본문 텍스트 — 5xx·타임아웃·연결 끊김은 retries 회까지 다시 시도한다.

    pause: 시도 사이에 더 쉬는 시간(초). 예전 백오프(1초·1.5초)로는 바로 다시 끊기는
          서버(전북교육청 www.jbe.go.kr)가 있어, 그런 소스만 더 길게 쉬게 한다.
    """
    target = build_url(url, params)
    last: Exception | None = None
    for attempt in range(retries + 1):
        if attempt and pause:
            time.sleep(pause * attempt)
        request = urllib.request.Request(target, headers={**DEFAULT_HEADERS, **(headers or {})})
        try:
            with _OPENER.open(request, timeout=timeout) as response:
                charset = response.headers.get_content_charset() or "utf-8"
                return response.read().decode(charset, errors="replace")
        except urllib.error.HTTPError as error:
            last = error
            # 429(요청 과다)는 잠깐 사이에 여러 글을 받을 때 온다 — 5xx 와 같이 한 번 더 시도한다
            if error.code < 500 and error.code not in (408, 429):
                raise ApiError(f"HTTP {error.code} — {_redact(target)}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            last = error
        except (RemoteDisconnected, ConnectionError, HTTPException) as error:
            # 전북교육청(www.jbe.go.kr)은 TLS 핸드셰이크까지 받고 요청을 보내면 응답 없이 끊는다
            # (2026-12-06: curl·브라우저·클라우드 어디서도 ERR_EMPTY_RESPONSE). 한 번은 다시 시도하고,
            # 그래도 안 되면 "왜 실패했는지"를 남긴다 — 예전에는 RemoteDisconnected 가 그대로 올라가
            # 관리자 화면에 원인 없이 실패로만 뽀였다.
            last = error
        if attempt < retries:
            time.sleep(1.5**attempt)
    if isinstance(last, (RemoteDisconnected, ConnectionError, HTTPException)):
        # 몇 번 시도했는지 남긴다 — 아침 보고에 '소스 장애(3회 시도)'로 보이게 (2026-12-09)
        raise ApiError(
            f"서버가 연결을 끊었습니다({type(last).__name__}"
            f"{' — 응답 없이 종료' if not str(last).strip() else ''}, {retries + 1}회 시도) — {_redact(target)}"
        ) from last
    if isinstance(last, urllib.error.URLError):
        # 2026-12-18: URLError 만 적으면 DNS·TLS·타임아웃 중 무엇이었는지 알 수 없었다 — 원인(reason)을 붙인다
        reason = getattr(last, "reason", None)
        why = f" — {type(reason).__name__}: {reason}" if reason is not None else ""
        raise ApiError(f"요청이 실패했습니다({type(last).__name__}{why}) — {_redact(target)}") from last
    raise ApiError(f"요청이 실패했습니다({type(last).__name__}) — {_redact(target)}")


def head_status(url: str, *, timeout: float = 20) -> int:
    """살아 있는 소스인지 확인만 한다 — HEAD 가 막힌 곳은 GET 으로 한 글자만 받는다."""
    request = urllib.request.Request(url, headers=DEFAULT_HEADERS, method="HEAD")
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except (urllib.error.URLError, TimeoutError) as error:
        raise ApiError(f"연결 실패({type(error).__name__}) — {_redact(url)}") from error


def get_json(url: str, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
    text = get_text(url, params, **kwargs)
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise ApiError(f"JSON 이 아닌 응답입니다 — {text[:200]!r}") from error
