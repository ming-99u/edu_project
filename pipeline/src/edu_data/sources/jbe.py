"""전북특별자치도교육청 CMS 게시판 어댑터 (/board/list.jbe · /board/view.jbe).

전북교육청은 전자정부 표준프레임워크도 오픈웍스도 아닌 자체 CMS(`*.jbe`)를 쓴다.

    목록  /office/board/list.jbe?boardId=<게시판>&menuCd=<메뉴>
    상세  /board/view.jbe?boardId=<게시판>&dataSid=<글번호>&paging=ok&...
    첨부  /office/board/download.jbe?boardId=..&dataSid=..&fileSid=..&token=..

화면 구조 (2026-12-02 실측: jbe.go.kr 재무과 부서자료실)
    목록  <td class="title"><a href="/board/view.jbe?...dataSid=1211190" title="제목">제목</a></td>
          <td data-cell-header="작성일 :">2026-11-11</td>
    상세  <div class="bbs_view"><div class="bbs_vtop"><h4>제목</h4> ... <li><strong>작성일</strong> : 2026-11-11</li>
          <div class="bbs_con">본문</div><p class="bbs_filedown"><a href="...download.jbe..." title="파일.hwpx">파일.hwpx (30 kb)</a>
"""

from __future__ import annotations

import html as html_lib
import re
import sys
import urllib.parse
from dataclasses import dataclass
from typing import Any, Callable

from .. import http, normalize
from ..models import NormalizedProgram
from .common import make_program

_TAG = re.compile(r"<[^>]+>")
_DATE = re.compile(r"20\d{2}-\d{1,2}-\d{1,2}")
_VIEW_LINK = re.compile(
    r'<a\b[^>]*href="(?P<href>[^"]*view\.jbe\?[^"]*dataSid=(?P<sid>\d+)[^"]*)"[^>]*(?:title="(?P<title>[^"]*)")?[^>]*>(?P<body>.*?)</a>',
    re.S | re.I,
)
_DOC_EXT = (".hwp", ".hwpx", ".hml", ".pdf", ".docx", ".xlsx", ".pptx", ".zip", ".alz")


@dataclass(frozen=True)
class JbeSource:
    code: str
    label: str
    base_url: str
    board_id: str
    menu_cd: str
    org: str
    region: str
    default_category: str = "맞춤형복지"
    list_path: str = "/office/board/list.jbe"
    notes: str = ""
    title_keywords: tuple[str, ...] = ()


@dataclass
class JbeEntry:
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


def parse_list(page: str, base_url: str) -> list[JbeEntry]:
    entries: list[JbeEntry] = []
    seen: set[str] = set()
    for match in _VIEW_LINK.finditer(page):
        sid = match.group("sid")
        if sid in seen:
            continue
        title = _strip(match.group("title") or "")
        if not title:
            title = _strip(match.group("body")).split(" (")[0]
        if not title:
            continue
        seen.add(sid)
        row_start = page.rfind("<tr", 0, match.start())
        row_end = page.find("</tr>", match.end())
        row = page[row_start:row_end] if row_start >= 0 and row_end > row_start else ""
        text = _strip(row)
        date = _DATE.search(text)
        views_cells = re.findall(r'<td\b[^>]*data-cell-header="조회\s*:?"[^>]*>(.*?)</td>', row, re.S)
        views = int(_strip(views_cells[0]).replace(",", "")) if views_cells and re.fullmatch(r"[\d,]+", _strip(views_cells[0])) else 0
        cells = re.findall(r'<td\b[^>]*data-cell-header="작성자\s*:?"[^>]*>(.*?)</td>', row, re.S)
        author = _strip(cells[0]) if cells else ""
        entries.append(
            JbeEntry(
                ntt_sn=sid,
                title=title,
                posted_at=date.group(0) if date else None,
                author=author,
                views=views,
            )
        )
    return entries


def parse_detail(page: str, base_url: str) -> dict[str, Any]:
    title = ""
    title_match = re.search(r'<div\b[^>]*class="[^"]*bbs_vtop[^"]*"[^>]*>\s*<h4[^>]*>(.*?)</h4>', page, re.S)
    if title_match:
        title = _strip(title_match.group(1))

    body_text = ""
    body_match = re.search(r'<div\b[^>]*class="[^"]*bbs_con[^"]*"[^>]*>(.*?)</div>\s*<p\b[^>]*class="[^"]*bbs_filedown', page, re.S)
    if not body_match:
        body_match = re.search(r'<div\b[^>]*class="[^"]*bbs_con[^"]*"[^>]*>(.*?)</div>', page, re.S)
    if body_match:
        body_text = normalize.html_to_text(body_match.group(1).replace("<br />", "\n").replace("<br>", "\n"))

    attachments: list[dict[str, str]] = []
    seen: set[str] = set()
    for match in re.finditer(r'<a\b[^>]*href="(?P<href>[^"]*download\.jbe[^"]*)"[^>]*title="(?P<name>[^"]*)"[^>]*>(.*?)</a>', page, re.S | re.I):
        name = html_lib.unescape(match.group("name")).strip()
        url = _abs(base_url, match.group("href"))
        if not name.lower().endswith(_DOC_EXT) or not url.startswith("https://") or (name, url) in seen:
            continue
        seen.add((name, url))
        attachments.append({"name": name, "url": url})
    return {"title": title, "body_text": body_text, "attachments": attachments}


# 전북교육청은 브라우저가 아닌 요청·빠른 연속 요청을 응답 없이 끊는 경우가 있다.
# 2026-12-09 점검: 재무과 부서자료실(jbe_budget)이 12-05부터 나흘 연속 RemoteDisconnected 로
# 비어 있었다. 재시도·쉬는 시간·헤더를 보강하고, 실패하면 '몇 번 시도했는지'를 오류에 남긴다.
_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
    # 응답 없이 끊기는 서버 — 연결을 재사용(keep-alive)하지 않고 매번 새로 맺는다
    "Connection": "close",
}


class JbeBoard:
    """전북 CMS 게시판 하나 — EgovBoard 와 같은 메서드(entries/detail/to_program/collect)."""

    # 2026-12-19: 13일 연속 TLS 연결 끊김(TLS unexpected eof)으로 재시도가 45초×3회에 가까운 시간을 쓰고
    # 아침 수집 전체를 붙들었다. 타임아웃 20초·재시도 2회(총 3번 시도)로 줄여 최악의 대기를 1분 안쪽으로 묶는다.
    # 헤더·HTTP/1.0·HTTP/2·TLS1.2 어느 방법으로도 연결이 끊겼다(curl 실측) — 방법을 바꾸기보다 빨리 포기한다.
    MAX_TIMEOUT = 20
    DEFAULT_RETRIES = 2

    def __init__(self, source: JbeSource, *, timeout: float = 20, retries: int = 2):
        self.source = source
        self.timeout = min(float(timeout or self.MAX_TIMEOUT), self.MAX_TIMEOUT)
        self.retries = retries

    def _headers(self) -> dict[str, str]:
        return {**_BROWSER_HEADERS, "Referer": self.source.base_url or "https://www.jbe.go.kr/"}

    def _get(self, url: str) -> str:
        # 타임아웃 20초·재시도 2회, 시도 사이 1초씩 쉬어 한 번 더 기회를 준다
        return http.get_text(
            url,
            timeout=self.timeout,
            retries=self.retries,
            headers=self._headers(),
            pause=1.0,
        )

    def _query(self, **extra: Any) -> str:
        params = {"boardId": self.source.board_id, "menuCd": self.source.menu_cd, **extra}
        return urllib.parse.urlencode(params)

    def list_url(self, page: int = 1) -> str:
        return f"{urllib.parse.urljoin(self.source.base_url, self.source.list_path)}?{self._query()}"

    def detail_url(self, ntt_sn: str) -> str:
        return f"{urllib.parse.urljoin(self.source.base_url, '/board/view.jbe')}?{self._query(dataSid=ntt_sn, paging='ok')}"

    def entries(self, page: int = 1) -> list[JbeEntry]:
        page_html = self._get(self.list_url(page))
        return parse_list(page_html, self.source.base_url)

    def detail(self, ntt_sn: str) -> dict[str, Any]:
        page_html = self._get(self.detail_url(ntt_sn))
        return parse_detail(page_html, self.source.base_url)

    def to_program(self, entry: JbeEntry, detail: dict[str, Any] | None = None) -> NormalizedProgram:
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
                # 1쪽이 막히면 그 소스는 이번 수집에서 통째로 0건이 된다. 예전에는 이유 없이 0건만 남아
                # 전북 재무과처럼 사흘 내리 빈 소스가 고장인지 새 글이 없는 것인지 알 수 없었다(2026-12-06).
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
