"""오픈웍스(openworks) 게시판 어댑터 — 경남교육청·서울교육청 부서 홈페이지가 이 CMS 를 쓴다.

전자정부 표준프레임워크(`selectNttList.do`)와 화면이 다르지만 주소 규칙은 단순하다.

    목록  /<site>/<dept?>/user/bbs/BD_selectBbsList.do?q_bbsSn=<게시판>
    상세  /<site>/<dept?>/user/bbs/BD_selectBbs.do?q_bbsSn=<게시판>&q_bbsDocNo=<글번호>
    첨부  /component/file/ND_fileDownload.do?q_fileSn=<파일>&q_fileId=<키>

화면 구조 (2026-12-02 실측: gne.go.kr 업무자료실, buseo.sen.go.kr 맞춤형복지제도 운영)
    목록  <td class="bbs_title"> ... <a href="BD_selectBbs.do?q_bbsSn=..&q_bbsDocNo=..">제목</a>
    상세  <h3 class="vtitle"><span class="tit">제목</span> / <div class="bd-view__vcontent">본문
    첨부  <a href="/component/file/ND_fileDownload.do?..." class="file">파일명.hwpx</a>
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
_DATE = re.compile(r"20\d{2}[.\-/]\s*\d{1,2}[.\-/]\s*\d{1,2}")
_DOC_LINK = re.compile(
    r'<a\b[^>]*href="(?P<href>[^"]*BD_selectBbs\.do\?[^"]*q_bbsDocNo=(?P<no>\d+)[^"]*)"[^>]*>(?P<body>.*?)</a>',
    re.S | re.I,
)
_ATTACH = re.compile(
    r'<a\b[^>]*href="(?P<href>[^"]*ND_fileDownload\.do[^"]*)"[^>]*>(?P<body>.*?)</a>',
    re.S | re.I,
)


@dataclass(frozen=True)
class OpenworksSource:
    """오픈웍스 게시판 하나. `code` 는 DB `source` 값이자 CLI `--source` 이름."""

    code: str
    label: str
    base_url: str
    bbs_sn: str
    org: str
    region: str
    default_category: str = "맞춤형복지"
    # 목록 경로 — 사이트마다 부서 경로가 붙는다(예: /buseo/bu08/user/bbs)
    list_path: str = "/user/bbs/BD_selectBbsList.do"
    notes: str = ""
    title_keywords: tuple[str, ...] = ()
    # 목록 조회에 함께 보내야 하는 게시판 파라미터 — (이름, 값) 쌍.
    # 오픈웍스 화면은 「부서 누리집 > 자료실」 메뉴(q_lwrkCdId)와 분류(q_clsfNo)를 주소에 함께 보내야
    # **그 부서의 자료실**을 보여 준다. 이 값이 없으면 같은 q_bbsSn 이라도 사이트 기본 게시판
    # (전체 공지)을 돌려주고, 자료실 글은 다른 부서 글이 섞여 최신 10건 밖으로 밀린다.
    # 2026-12-02 경남: q_lwrkCdId=15 를 빼면 최신 10건이 모두 총무과·정보공개 글이라
    # 맞춤형복지 지침 글이 한 건도 잡히지 않았다(0건).
    list_params: tuple[tuple[str, str], ...] = ()


@dataclass
class OpenworksEntry:
    ntt_sn: str
    title: str
    posted_at: str | None = None
    author: str = ""
    views: int = 0


def _strip(value: str) -> str:
    return normalize.clean(html_lib.unescape(_TAG.sub(" ", value or "")))


def _abs(base: str, href: str) -> str:
    href = html_lib.unescape(href.strip())
    if href.startswith("//"):
        return "https:" + href
    return urllib.parse.urljoin(base, href)


def parse_list(page: str, base_url: str) -> list[OpenworksEntry]:
    """목록 HTML → 글 목록. 같은 표 행의 등록일·조회수·등록자를 함께 읽는다."""
    entries: list[OpenworksEntry] = []
    seen: set[str] = set()
    for match in _DOC_LINK.finditer(page):
        number = match.group("no")
        if number in seen:
            continue
        title = _strip(match.group("body"))
        if not title:
            continue
        seen.add(number)
        # 이 링크가 속한 <tr> 안에서 날짜·조회수를 찾는다
        row_start = page.rfind("<tr", 0, match.start())
        row_end = page.find("</tr>", match.end())
        row = page[row_start:row_end] if row_start >= 0 and row_end > row_start else ""
        date = _DATE.search(_strip(row))
        cells = [_strip(cell) for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        numbers = [c for c in cells if re.fullmatch(r"[\d,]+", c or "")]
        # 표의 마지막 숫자 칸이 조회수다 (첫 숫자 칸은 글 번호)
        views = int(numbers[-1].replace(",", "")) if len(numbers) >= 2 else 0
        author = ""
        for cell in cells:
            if not cell or re.fullmatch(r"[\d,]+", cell) or _DATE.search(cell):
                continue
            if len(cell) <= 20:
                author = cell
        entries.append(
            OpenworksEntry(
                ntt_sn=number,
                title=title,
                posted_at=normalize.ymd(date.group(0)) if date else None,
                author=author,
                views=views,
            )
        )
    return entries


def parse_detail(page: str, base_url: str) -> dict[str, Any]:
    """상세 HTML → 제목·본문·첨부."""
    title = ""
    title_match = re.search(r'<h3\b[^>]*class="[^"]*vtitle[^"]*"[^>]*>(.*?)</h3>', page, re.S)
    if title_match:
        inner = re.search(r'<span\b[^>]*class="[^"]*tit[^"]*"[^>]*>(.*?)</span>', title_match.group(1), re.S)
        title = _strip(inner.group(1) if inner else title_match.group(1))

    body = ""
    body_match = re.search(r'<div\b[^>]*class="[^"]*bd-view__vcontent[^"]*"[^>]*>(.*?)</div>\s*(?:<div|<p class="bbs_filedown|<!--)', page, re.S)
    scope = body_match.group(1) if body_match else ""
    text_match = re.search(r'<div\b[^>]*class="[^"]*txt[^"]*"[^>]*>(.*?)</div>', scope, re.S) if scope else None
    if text_match:
        body = text_match.group(1)
    elif scope:
        body = scope
    body_text = normalize.html_to_text(body.replace("<br />", "\n").replace("<br>", "\n"))

    attachments: list[dict[str, str]] = []
    seen: set[str] = set()
    for match in _ATTACH.finditer(page):
        name = _strip(match.group("body"))
        url = _abs(base_url, match.group("href"))
        if not name or not url.startswith("https://") or (name, url) in seen:
            continue
        if not normalize_doc_name(name):
            continue
        seen.add((name, url))
        attachments.append({"name": name, "url": url})
    return {"title": title, "body_text": body_text, "attachments": attachments}


_DOC_EXT = (".hwp", ".hwpx", ".hml", ".pdf", ".docx", ".xlsx", ".pptx", ".zip", ".alz")


def normalize_doc_name(name: str) -> bool:
    return name.lower().strip().endswith(_DOC_EXT)


class OpenworksBoard:
    """오픈웍스 게시판 하나를 수집한다 — EgovBoard 와 같은 메서드(entries/detail/to_program/collect)."""

    def __init__(self, source: OpenworksSource, *, timeout: float = 30):
        self.source = source
        self.timeout = timeout

    def list_url(self, page: int = 1) -> str:
        # 오픈웍스 목록은 화면이 hidden input 을 폼으로 보낸다. GET 으로는 q_currPage 만 던지면
        # "잘못된 URL 입니다"(370바이트)가 오지만, 화면이 늘 함께 보내는 파라미터(q_clsfNo·q_lwrkCdId·
        # q_rowPerPage …)를 같이 붙이면 페이지·검색이 그대로 동작한다(2026-12-02 경남 2쪽 실측).
        # 그래서 list_params 가 있는 게시판은 쪽 번호까지 주소로 만든다.
        base = urllib.parse.urljoin(self.source.base_url, self.source.list_path)
        if not self.source.list_params:
            if page > 1:
                return ""
            return http.build_url(base, {"q_bbsSn": self.source.bbs_sn})
        params: dict[str, str] = {
            "q_bbsDocNo": "",
            "q_bbsSn": self.source.bbs_sn,
            "q_currPage": str(max(1, page)),
            "q_ctgryCd": "",
            "q_menu": "",
            "q_searchKeyTy": "",
            "q_searchVal": "",
        }
        params.update(dict(self.source.list_params))
        if not params.get("q_rowPerPage"):
            params["q_rowPerPage"] = "10"
        return http.build_url(base, params)

    def detail_url(self, ntt_sn: str) -> str:
        params = {"q_bbsSn": self.source.bbs_sn, "q_bbsDocNo": ntt_sn}
        path = self.source.list_path.replace("BD_selectBbsList.do", "BD_selectBbs.do")
        return http.build_url(urllib.parse.urljoin(self.source.base_url, path), params)

    def entries(self, page: int = 1) -> list[OpenworksEntry]:
        url = self.list_url(page)
        if not url:
            return []
        page_html = http.get_text(url, timeout=self.timeout, headers={"Referer": self.source.base_url})
        return parse_list(page_html, self.source.base_url)

    def detail(self, ntt_sn: str) -> dict[str, Any]:
        page_html = http.get_text(self.detail_url(ntt_sn), timeout=self.timeout, headers={"Referer": self.source.base_url})
        return parse_detail(page_html, self.source.base_url)

    def to_program(self, entry: OpenworksEntry, detail: dict[str, Any] | None = None) -> NormalizedProgram:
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
                    except Exception:  # noqa: BLE001 - 상세가 막혀도 목록 제목으로 남긴다
                        detail = {}
                program = self.to_program(entry, detail)
                out.append(program)
                if progress:
                    progress(program, {"name": program.name, "chars": len(program.attachment_text)})
                if limit and len(out) >= limit:
                    return out
        return out
