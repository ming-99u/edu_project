"""제주특별자치도교육청 CMS 게시판 어댑터 (/board/list.jje · /board/view.jje).

전북(`*.jbe`)과 같은 RFC 계열 CMS지만 화면 class 이름이 다르다. 전자정부·오픈웍스도 아니라
따로 둔다(2026-12-04 라이브 실측: jje.go.kr 총무과 자료실).

    목록  /board/list.jje?boardId=<게시판>&menuCd=<메뉴>&paging=ok&startPage=<n>
    상세  /board/view.jje?boardId=..&menuCd=..&paging=ok&dataSid=<글번호>
    첨부  /board/download.jje?boardId=..&menuCd=..&dataSid=..&fileSid=..

화면 구조
    목록  <td class="title"><a href="/board/view.jje?...dataSid=1302090" title="제목">제목</a></td>
          <td>2025-01-22</td>
    상세  <p class="bdvTit">제목</p> ... <span class="bdDate">2025-01-22</span>
          <div class="bdvCntWrap">본문</div>
          <a href="/board/download.jje?...fileSid=.." title="파일.pdf 다운받기">파일.pdf (384 kb)</a>

왜 추가했나 (2026-12-04)
  교원모아의 복무·휴가 자료가 부산 3건뿐이라 목록이 얇아 색인·광고에서 빠졌다(5건 미만 규칙).
  제주 총무과 자료실에는 지방공무원 유연근무제·포상휴가·장기재직휴가·시간외근무 연가전환
  운영지침이 공지로 올라 있어, 한 게시판에서 복무·휴가 지침을 4건 이상 확보할 수 있다.
"""

from __future__ import annotations

import html as html_lib
import re
import sys
import urllib.parse
from dataclasses import dataclass
from typing import Any, Callable

from .. import http, normalize
from ..http import ApiError
from ..models import NormalizedProgram
from .common import make_program

_TAG = re.compile(r"<[^>]+>")
_DATE = re.compile(r"20\d{2}-\d{1,2}-\d{1,2}")
_VIEW_LINK = re.compile(
    r'<a\b[^>]*href="(?P<href>[^"]*view\.jje\?[^"]*dataSid=(?P<sid>\d+)[^"]*)"[^>]*title="(?P<title>[^"]*)"',
    re.S | re.I,
)
_DOC_EXT = (".hwp", ".hwpx", ".hml", ".pdf", ".docx", ".xlsx", ".pptx", ".zip", ".alz")
# 전북(jbe.py)과 같은 이유의 헤더 — 2026-12-18 URLError 로 하루 빠진 뒤 브라우저에 가깝게 보낸다
_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
    # 응답을 잠깐 끊는 서버 — 연결을 재사용(keep-alive)하지 않고 매번 새로 맺는다
    "Connection": "close",
}


@dataclass(frozen=True)
class JjeSource:
    code: str
    label: str
    base_url: str
    board_id: str
    menu_cd: str
    org: str
    region: str
    default_category: str = "복무·휴가"
    list_path: str = "/board/list.jje"
    notes: str = ""
    title_keywords: tuple[str, ...] = ()
    # 최신순 20건 컷에서 이 소스가 먼저 예약하는 자리 — 복무·휴가 지침은 몇 달에 1건이라
    # 한 번에 모아 두지 않으면 목록이 5건을 넘지 못한다(2026-12-04)
    min_per_run: int = 1


@dataclass
class JjeEntry:
    ntt_sn: str
    title: str
    posted_at: str | None = None
    author: str = ""
    views: int = 0


def _strip(value: str) -> str:
    return normalize.clean(html_lib.unescape(_TAG.sub(" ", value or "")))


def _abs(base: str, href: str) -> str:
    href = html_lib.unescape(href.strip())
    return urllib.parse.urljoin(base, href) if not href.startswith("//") else "https:" + href


def parse_list(page: str) -> list[JjeEntry]:
    entries: list[JjeEntry] = []
    seen: set[str] = set()
    for match in _VIEW_LINK.finditer(page):
        sid = match.group("sid")
        if sid in seen:
            continue
        title = _strip(match.group("title") or "")
        if not title:
            continue
        seen.add(sid)
        row_start = page.rfind("<tr", 0, match.start())
        row_end = page.find("</tr>", match.end())
        row = page[row_start:row_end] if row_start >= 0 and row_end > row_start else ""
        date = _DATE.search(_strip(row))
        entries.append(JjeEntry(ntt_sn=sid, title=title, posted_at=date.group(0) if date else None))
    return entries


def parse_detail(page: str, base_url: str) -> dict[str, Any]:
    title = ""
    title_match = re.search(r'<p\b[^>]*class="[^"]*bdvTit[^"]*"[^>]*>(.*?)</p>', page, re.S)
    if title_match:
        title = _strip(title_match.group(1))

    body_text = ""
    body_match = re.search(r'<div\b[^>]*class="[^"]*bdvCntWrap[^"]*"[^>]*>(.*?)</div>\s*</div>', page, re.S)
    if not body_match:
        body_match = re.search(r'<div\b[^>]*class="[^"]*bdvCntWrap[^"]*"[^>]*>(.*?)</div>', page, re.S)
    if body_match:
        body_text = normalize.html_to_text(
            body_match.group(1).replace("<br />", "\n").replace("<br>", "\n")
        )

    attachments: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for match in re.finditer(
        r'<a\b[^>]*href="(?P<href>[^"]*download\.jje[^"]*)"[^>]*title="(?P<title>[^"]*)"',
        page,
        re.S | re.I,
    ):
        name = html_lib.unescape(match.group("title")).strip()
        name = re.sub(r"\s*다운받기\s*$", "", name)
        url = _abs(base_url, match.group("href"))
        if not name.lower().endswith(_DOC_EXT) or not url.startswith("https://") or (name, url) in seen:
            continue
        seen.add((name, url))
        attachments.append({"name": name, "url": url})
    return {"title": title, "body_text": body_text, "attachments": attachments}


def _alternate_url(url: str) -> str:
    """jje.go.kr 주소의 www 유무를 바꾼 같은 주소 — 호스트 한쪽이 막힐 때 대비."""
    parts = urllib.parse.urlsplit(url)
    host = parts.netloc
    if host not in ("www.jje.go.kr", "jje.go.kr"):
        return ""
    alternate = host[4:] if host.startswith("www.") else "www." + host
    return urllib.parse.urlunsplit((parts.scheme, alternate, parts.path, parts.query, parts.fragment))


class JjeBoard:
    """제주 CMS 게시판 하나 — EgovBoard 와 같은 메서드(entries/detail/to_program/collect)."""

    def __init__(self, source: JjeSource, *, timeout: float = 30):
        self.source = source
        self.timeout = timeout

    def _query(self, **extra: Any) -> str:
        params = {"boardId": self.source.board_id, "menuCd": self.source.menu_cd, "paging": "ok", **extra}
        return urllib.parse.urlencode(params)

    def list_url(self, page: int = 1) -> str:
        return f"{urllib.parse.urljoin(self.source.base_url, self.source.list_path)}?{self._query(startPage=max(1, page))}"

    def detail_url(self, ntt_sn: str) -> str:
        return f"{urllib.parse.urljoin(self.source.base_url, '/board/view.jje')}?{self._query(dataSid=ntt_sn)}"

    def _text(self, url: str) -> str:
        """제주 게시판 요청 — 간격을 두고 다시 시도하고, 안 되면 www 유무를 바꾼 주소로 한 번 더 본다.

        2026-12-18 `jje_hr` 이 `URLError` 로 하루 빠졌다. `http.get_text` 는 URLError 를 1초·1.5초 간격으로
        3번까지 다시 시도하지만, 서버가 잠깐 응답을 끊는 순간에는 그 사이에 끝나 버린다.
        여기서는 시도 사이를 더 쉬고(pause=2초), 같은 호스트가 계속 막히면 다른 호스트 이름으로도 본다.
        두 주소가 모두 실패하면 그 이유를 함께 올려 로그·상태에 남긴다.
        """
        errors: list[str] = []
        candidates = [(url, 3, 2.0)]
        alternate = _alternate_url(url)
        if alternate:
            candidates.append((alternate, 2, 2.0))
        headers = {**_BROWSER_HEADERS, "Referer": self.source.base_url or "https://www.jje.go.kr/"}
        for candidate, retries, pause in candidates:
            try:
                return http.get_text(
                    candidate,
                    timeout=max(self.timeout, 45),
                    retries=retries,
                    pause=pause,
                    headers=headers,
                )
            except Exception as error:  # noqa: BLE001 — 두 주소의 실패 이유를 합쳐서 올린다
                host = urllib.parse.urlsplit(candidate).netloc
                errors.append(f"{host}: {type(error).__name__}: {error}")
        raise ApiError("제주 게시판 요청 실패 — " + " / ".join(errors))

    def entries(self, page: int = 1) -> list[JjeEntry]:
        page_html = self._text(self.list_url(page))
        return parse_list(page_html)

    def detail(self, ntt_sn: str) -> dict[str, Any]:
        page_html = self._text(self.detail_url(ntt_sn))
        return parse_detail(page_html, self.source.base_url)

    def to_program(self, entry: JjeEntry, detail: dict[str, Any] | None = None) -> NormalizedProgram:
        detail = detail or {}
        return make_program(
            source_code=self.source.code,
            source_label=self.source.label,
            source_id=entry.ntt_sn,
            url=self.detail_url(entry.ntt_sn),
            title=str(detail.get("title") or entry.title),
            body_text=str(detail.get("body_text") or ""),
            org=self.source.org,
            region=self.source.region,
            default_category=self.source.default_category,
            posted_at=entry.posted_at,
            views=entry.views,
            author=entry.author,
            attachments=list(detail.get("attachments") or []),
        )

    def collect(
        self,
        *,
        pages: int = 1,
        limit: int | None = None,
        with_detail: bool = True,
        progress: Callable[[NormalizedProgram, dict[str, Any]], None] | None = None,
    ) -> list[NormalizedProgram]:
        out: list[NormalizedProgram] = []
        seen: set[str] = set()
        for page in range(1, max(1, pages) + 1):
            try:
                entries = self.entries(page)
            except Exception as error:  # noqa: BLE001 - 게시판 하나가 죽어도 나머지는 수집한다
                # 1쪽이 막히면 그 소스는 이번 수집에서 통째로 0건이 된다 — 이유를 로그에 남긴다(2026-12-06)
                if page == 1:
                    raise
                print(f"  ! {self.source.code} {page}쪽 목록 실패: {type(error).__name__}: {error}", file=sys.stderr, flush=True)
                break
            if not entries:
                break
            for entry in entries:
                if entry.ntt_sn in seen:
                    continue
                if self.source.title_keywords and not any(word in entry.title for word in self.source.title_keywords):
                    continue
                seen.add(entry.ntt_sn)
                detail: dict[str, Any] = {}
                if with_detail:
                    try:
                        detail = self.detail(entry.ntt_sn)
                    except Exception:  # noqa: BLE001
                        detail = {}
                program = self.to_program(entry, detail)
                out.append(program)
                if progress:
                    progress(program, {"name": program.name, "chars": len(program.attachment_text)})
                if limit and len(out) >= limit:
                    return out
        return out
