"""전자정부 표준프레임워크 게시판 공통 어댑터.

교육청·교육지원청·복지센터 홈페이지는 대부분 전자정부 표준프레임워크 기본 게시판을 쓴다.
주소 모양이 같다:

    목록  /<site>/<dept?>/na/ntt/selectNttList.do?mi=<메뉴>&bbsId=<게시판>
    상세  /<site>/<dept?>/na/ntt/selectNttInfo.do?mi=<메뉴>&bbsId=<게시판>&nttSn=<글번호>

화면 HTML 은 사이트마다 조금씩 다르지만 다음 세 가지는 같다.

* 목록의 제목 링크: ``<a ... class="nttInfoBtn" data-id="<글번호>">제목</a>``
* 상세 본문: ``<div class="bbsV_cont">``, 제목 ``<div class="bbs_ViewA">`` 안의 ``<h3>``
* 첨부: ``previewAjax('<원본주소>', '<이름>')`` · ``AddUploadedFile(..., '<이름>', '<원본주소>')`` ·
  ``<a href="...nttFileDownload.do?fileKey=...">이름</a>``

첨부 원본 주소(previewAjax·AddUploadedFile)를 먼저 쓴다. fileKey 다운로드는 세션·Referer 를
요구하는 사이트가 있어(경기도교육청교직원복지센터) 원본 주소가 있을 때는 쓰지 않는다.
"""

from __future__ import annotations

import datetime as dt
import html as html_lib
import re
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from .. import http, normalize
from ..models import NormalizedProgram

ALLOWED_EXT = (".hwp", ".hwpx", ".hml", ".pdf", ".docx", ".xlsx", ".pptx", ".zip", ".alz")
SKIP_NAME_EXT = (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".svg")

_TAG = re.compile(r"<[^>]+>")
_NTT_LINK = re.compile(r"<a\b(?P<attrs>[^>]*\bclass=\"[^\"]*nttInfoBtn[^\"]*\"[^>]*)>(?P<body>.*?)</a>", re.S | re.I)
_DATA_ID = re.compile(r"data-id=\"(\d+)\"")
_TITLE_ATTR = re.compile(r"title=\"([^\"]*)\"")
_DATE_TEXT = re.compile(r"(20\d{2})[.\-/](\d{1,2})[.\-/](\d{1,2})")
_VIEWS = re.compile(r"조회\s*수?\s*:?\s*([\d,]+)")
_TOTAL = re.compile(r"전체\s*<strong>\s*([\d,]+)")
# 차단·리다이렉트 응답 — 해외 러너에서 인천교육청이 77바이트 메타 리프레시만 돌려줬다(2026-12-20)
_META_REFRESH = re.compile(r"<meta[^>]+http-equiv=[\"']?refresh", re.I)
_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
    # 브라우저가 페이지를 열 때 같이 보내는 표준 헤더 — 2027-01-02 인천 ice_labor 반복 차단 대비
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-User": "?1",
    "Sec-Fetch-Site": "same-origin",
}
# 차단 응답 뒤 홈 워밍업과 재시도 사이에 쉬는 시간(초)
BLOCKED_RETRY_PAUSE = 1.5


def blocked_reason(page_html: str) -> str:
    """목록 응답이 게시판이 아니라 차단·리다이렉트 껍데기인지 본다 — 빈 문자열이면 정상."""
    text = page_html or ""
    size = len(text.encode("utf-8"))
    if _META_REFRESH.search(text) and size < 4000:
        target = re.search(r"url=([^\"'>\s]+)", text, re.I)
        suffix = f" → {target.group(1)}" if target else ""
        return f"메타 리프레시만 반환({size}바이트{suffix})"
    if size < 600 and "nttInfoBtn" not in text and "nttinfobtn" not in text.lower():
        return f"게시판 목록이 아닌 짧은 응답({size}바이트)"
    return ""


@dataclass(frozen=True)
class BoardSource:
    """게시판 하나. `code` 는 DB `programs.source` 값이자 CLI `--source` 이름."""

    code: str
    label: str
    base_url: str
    list_path: str
    bbs_id: str
    mi: str
    org: str
    region: str
    default_category: str = "맞춤형복지"
    list_page_size: int = 10
    notes: str = ""
    # 제목에 이 낱말이 하나도 없으면 건너뛴다 — 보도자료처럼 게시판 전체가 우리 주제가 아닌 곳에 쓴다
    title_keywords: tuple[str, ...] = ()
    # 해외 IP·자동 요청을 막는 게시판(인천 ice_labor)은 브라우저 헤더를 함께 보낸다 (2026-12-20)
    use_browser_headers: bool = False
    # 한 번 수집에서 이보다 적게 나오면 0건·차단 경고로 올린다(0 이면 검사 안 함) (2026-12-20)
    min_expected: int = 0


@dataclass
class ListEntry:
    ntt_sn: str
    title: str
    posted_at: str | None = None
    author: str = ""
    views: int = 0
    note: str = ""


@dataclass
class Attachment:
    name: str
    url: str


@dataclass
class Detail:
    title: str = ""
    author: str = ""
    posted_at: str | None = None
    views: int = 0
    body_html: str = ""
    body_text: str = ""
    # 게시판이 따로 입력한 '접수기간' 필드(예: 2026/12/23 ~ 2027/01/05) — 본문 문장과 다를 수 있다(2026-12-24)
    receipt_period: str = ""
    attachments: list[Attachment] = field(default_factory=list)


def _strip(value: str) -> str:
    return normalize.clean(html_lib.unescape(_TAG.sub(" ", value or "")))


def _abs(base: str, href: str) -> str:
    href = html_lib.unescape(href.strip())
    if href.startswith("//"):
        return "https:" + href
    return urllib.parse.urljoin(base, href)


def _ext_of(name: str, url: str) -> str:
    for value in (name, urllib.parse.urlsplit(url).path):
        lower = value.lower().strip()
        for ext in ALLOWED_EXT:
            if lower.endswith(ext):
                return ext
    return ""


def _is_attachment_name(name: str) -> bool:
    lower = (name or "").lower()
    return not lower.endswith(SKIP_NAME_EXT)


def _div_block(page: str, class_name: str) -> str:
    """`class="bbsV_cont"` div 안쪽만 — 안에 div 가 겹쳐도 짝을 세어 자른다."""
    match = re.search(r"<div\b[^>]*class=\"[^\"]*\b" + re.escape(class_name) + r"\b[^\"]*\"[^>]*>", page)
    if not match:
        return ""
    start = match.end()
    depth = 1
    pos = start
    for token in re.finditer(r"<div\b[^>]*>|</div\s*>", page[start:], re.I):
        if token.group(0).lower().startswith("</div"):
            depth -= 1
        else:
            depth += 1
        pos = start + token.end()
        if depth == 0:
            return page[start : start + token.start()]
    return page[start : pos or len(page)]


def parse_list(page: str, base_url: str) -> list[ListEntry]:
    """목록 HTML → 글 목록. 날짜·작성자는 제목 뒤 같은 행의 글자에서 찾는다."""
    entries: list[ListEntry] = []
    matches = list(_NTT_LINK.finditer(page))
    for index, match in enumerate(matches):
        attrs = match.group("attrs")
        id_match = _DATA_ID.search(attrs)
        if not id_match:
            continue
        body = match.group("body")
        # 경기도교육청 보도자료처럼 <a> 안에 카드 전체(등록일·조회수)가 들어간 곳이 있어
        # title 속성이 있으면 그쪽을 제목으로 쓴다. 없으면 링크 글자에서 꼬리표를 걷어낸다.
        title_match = _TITLE_ATTR.search(attrs)
        title = _strip(title_match.group(1)) if title_match else ""
        if not title:
            title = re.split(r"\s*(?:등록일|조회\s*수)\s*:", _strip(body))[0]
        if not title:
            continue
        # 이 링크가 끝난 뒤 다음 제목 링크 전까지가 같은 행(또는 카드)의 나머지 글자다
        tail_end = matches[index + 1].start() if index + 1 < len(matches) else min(len(page), match.end() + 2500)
        window_start = match.start()
        tail = page[match.end() : min(tail_end, match.end() + 2500)]
        row_start = page.rfind("<tr", 0, window_start)
        row = page[row_start:match.end()] if row_start >= 0 and match.start() - row_start < 4000 else ""
        author = ""
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if cells:
            texts = [_strip(cell) for cell in cells]
            texts = [t for t in texts if t and not t.isdigit() and not _DATE_TEXT.search(t)]
            if texts:
                author = texts[-1][:40]
        tail_date = _DATE_TEXT.search(tail) or _DATE_TEXT.search(_strip(body))
        posted = normalize.ymd(tail_date.group(0)) if tail_date else None
        views_match = _VIEWS.search(tail) or _VIEWS.search(_strip(body))
        views = int(views_match.group(1).replace(",", "")) if views_match else 0
        if not posted and row:
            row_date = _DATE_TEXT.search(row)
            posted = normalize.ymd(row_date.group(0)) if row_date else None
        entries.append(ListEntry(ntt_sn=id_match.group(1), title=title, posted_at=posted, author=author, views=views))
    return entries


def parse_attachments(page: str, base_url: str) -> list[Attachment]:
    """상세 HTML → 첨부 목록. 원본 주소 우선, fileKey 다운로드는 원본이 없을 때만."""
    found: list[tuple[str, str, bool]] = []  # (name, url, is_direct)

    for match in re.finditer(r"previewAjax\(\s*'([^']+)'\s*,\s*'([^']*)'", page):
        url, name = match.group(1), html_lib.unescape(match.group(2))
        if _is_attachment_name(name):
            found.append((name, _abs(base_url, url), True))

    for match in re.finditer(r"AddUploadedFile\(\s*'[^']*'\s*,\s*'([^']+)'\s*,\s*'([^']+)'", page):
        name, url = html_lib.unescape(match.group(1)), match.group(2)
        if _is_attachment_name(name):
            found.append((name, _abs(base_url, url), True))

    for match in re.finditer(r"<a\b[^>]*href=\"([^\"]*(?:nttFileDownload|fileDownload)[^\"]*)\"[^>]*>(.*?)</a>", page, re.S | re.I):
        url, inner = match.group(1), _strip(match.group(2))
        if inner and _is_attachment_name(inner):
            found.append((inner, _abs(base_url, url), False))

    # 이름이 이미지인데 원본 주소 확장자가 문서인 경우(미리보기 아이콘)는 이름 쪽을 믿는다.
    direct_names = {name for name, _url, direct in found if direct}
    out: list[Attachment] = []
    seen: set[str] = set()
    for name, url, direct in found:
        if not url.startswith("https://"):
            continue
        if not direct and any(name == direct_name for direct_name in direct_names):
            continue
        key = (name, url)
        if key in seen:
            continue
        ext = _ext_of(name, url)
        if not ext:
            # fileKey 주소에 이름 확장자가 없으면 문서일 확률이 낮다 — 버린다
            continue
        seen.add(key)
        out.append(Attachment(name=name, url=url))
    return out


def parse_detail(page: str, base_url: str) -> Detail:
    detail = Detail()
    view_match = re.search(r"<div\b[^>]*class=\"[^\"]*\bbbs_ViewA\b[^\"]*\"[^>]*>(.*?)</div>\s*(?:<!--|</div>)", page, re.S)
    scope = view_match.group(1) if view_match else page
    title_match = re.search(r"<h3[^>]*>(.*?)</h3>", scope or page, re.S)
    if title_match:
        detail.title = _strip(title_match.group(1))
    if not detail.title:
        meta = re.search(r"<meta\b[^>]*property=\"og:title\"[^>]*content=\"([^\"]*)\"", page)
        detail.title = _strip(meta.group(1)) if meta else ""

    meta_block = re.search(r"<ul\b[^>]*class=\"[^\"]*\bbbsV_data\b[^\"]*\"[^>]*>(.*?)</ul>", page, re.S)
    if meta_block:
        for item in re.findall(r"<li[^>]*>(.*?)</li>", meta_block.group(1), re.S):
            strong = re.search(r"<strong[^>]*>(.*?)</strong>", item, re.S)
            label = _strip(strong.group(1)) if strong else ""
            value = _strip(item.replace(strong.group(0), "")) if strong else ""
            if label.startswith("작성자") and value:
                detail.author = value[:40]
            elif label.startswith(("등록일", "작성일")):
                detail.posted_at = normalize.ymd(value)
            elif label.startswith("조회"):
                try:
                    detail.views = int(re.sub(r"[^\d]", "", value) or 0)
                except ValueError:
                    detail.views = 0
            elif label.startswith("접수기간"):
                # 본문 문장과 별개로 게시판이 구조화해 받는 접수 기간 (2026-12-24 pen_job:1187309)
                detail.receipt_period = value

    body = _div_block(page, "bbsV_cont")
    detail.body_html = body
    detail.body_text = normalize.html_to_text(body)
    detail.attachments = parse_attachments(page, base_url)
    return detail


class EgovBoard:
    """게시판 하나를 수집한다."""

    def __init__(self, source: BoardSource, *, timeout: float = 30):
        self.source = source
        self.timeout = timeout

    # ── 주소 ──────────────────────────────────────────────
    def list_url(self, page: int = 1) -> str:
        params = {"mi": self.source.mi, "bbsId": self.source.bbs_id, "currPage": page}
        return http.build_url(urllib.parse.urljoin(self.source.base_url, self.source.list_path), params)

    def detail_url(self, ntt_sn: str) -> str:
        params = {"mi": self.source.mi, "bbsId": self.source.bbs_id, "nttSn": ntt_sn}
        path = self.source.list_path.replace("selectNttList.do", "selectNttInfo.do")
        return http.build_url(urllib.parse.urljoin(self.source.base_url, path), params)

    # ── 수집 ──────────────────────────────────────────────
    def _headers(self) -> dict[str, str]:
        headers = {"Referer": self.source.base_url}
        if getattr(self.source, "use_browser_headers", False):
            headers = {**_BROWSER_HEADERS, **headers}
        return headers

    def entries(self, page: int = 1) -> list[ListEntry]:
        page_html = http.get_text(self.list_url(page), timeout=self.timeout, headers=self._headers())
        reason = blocked_reason(page_html)
        if reason and getattr(self.source, "use_browser_headers", False):
            # 2027-01-02: 인천 ice_labor 가 해외 러너에서 가끔 77바이트 메타 리프레시(→ /law/main.do)만
            # 돌려준다(12-20·12-24·12-30·1-2). 정상 브라우저가 하듯 홈을 먼저 열어 세션 쿠키를 받고
            # 한 번만 다시 요청한다 — 사이트 차단을 피하는 우회가 아니라 브라우저형 요청 보완이다.
            page_html = self._warmup_and_retry(page)
            reason = blocked_reason(page_html)
        if reason:
            # 0건 성공으로 넘기면 게시판이 비어 버린다 — 차단/리다이렉트는 오류로 올린다
            raise http.BlockedError(f"게시판 목록이 차단 응답입니다 — {reason}")
        return parse_list(page_html, self.source.base_url)

    def _warmup_and_retry(self, page: int) -> str:
        """차단 응답 뒤 홈을 한 번 열어 세션 쿠키를 받고, 목록을 한 번 다시 부른다."""
        try:
            warm_headers = {**_BROWSER_HEADERS, "Sec-Fetch-Site": "none"}
            http.get_text(self.source.base_url, timeout=self.timeout, headers=warm_headers)
        except Exception:  # noqa: BLE001 - 워밍업이 실패해도 재시도 자체는 한다
            pass
        time.sleep(BLOCKED_RETRY_PAUSE)
        return http.get_text(self.list_url(page), timeout=self.timeout, headers=self._headers())

    def detail(self, ntt_sn: str) -> Detail:
        page_html = http.get_text(self.detail_url(ntt_sn), timeout=self.timeout, headers=self._headers())
        return parse_detail(page_html, self.source.base_url)

    def to_program(self, entry: ListEntry, detail: Detail | None = None) -> NormalizedProgram:
        detail = detail or Detail()
        title = normalize.clean(detail.title or entry.title)
        body_text = detail.body_text
        posted = detail.posted_at or entry.posted_at
        posted_iso = posted or dt.date.today().isoformat()
        category = normalize.classify(title, body_text, default=self.source.default_category)
        # 해 없는 표 행("접수기간 | 12. 9. ~ 12. 15.")은 게시일의 해를 물려받는다
        start, end = normalize.parse_period(f"{title}\n{body_text}", posted_at=posted_iso)
        deadline = normalize.parse_deadline(body_text, posted_at=posted_iso) or end
        body_start, body_end = start, end
        # 게시판 '접수기간' 필드는 본문 문장보다 구조화된 값이라, 둘이 다르면 필드를 우선하고 충돌을 남긴다.
        # 2026-12-24 pen_job:1187309: 본문 "2026.12.23.~2027.1.6." vs 필드 "2026/12/23 ~ 2027/01/05".
        field_start = field_end = None
        if detail.receipt_period:
            field_start, field_end = normalize.parse_period(
                f"접수기간 {detail.receipt_period}", posted_at=posted_iso
            )
        field_conflict = bool(field_start or field_end) and (field_start, field_end) != (body_start, body_end)
        if field_start or field_end:
            start = field_start or start
            end = field_end or end
            deadline = end or deadline
        summary_lines = normalize.split_sentences(body_text, limit=2)
        summary = " ".join(summary_lines)[:300]
        amount = extract_amount(body_text)
        target = extract_target(body_text)
        contact = extract_contact(body_text)
        apply_method = extract_apply_method(body_text)
        extra: dict[str, Any] = {"board": self.source.label, "site": urllib.parse.urlsplit(self.source.base_url).netloc, "body_text": body_text[:4000]}
        if field_conflict:
            extra["date_conflict"] = {
                "board_body": {"start": body_start, "end": body_end},
                "board_field": {"start": field_start, "end": field_end},
            }
        # 게시일보다 1년 이상 뒤인 날짜 — 요일로 확인하지 못한 연도 오기 후보(2026-12-19)
        if any(normalize.future_date_suspect(value, posted_at=posted_iso) for value in (start, end, deadline)):
            extra["date_suspect"] = True
        return NormalizedProgram(
            source=self.source.code,
            source_id=entry.ntt_sn,
            name=title,
            url=self.detail_url(entry.ntt_sn),
            category=category,
            region=self.source.region,
            provider=self.source.org,
            agency=self.source.org,
            contact=contact,
            target=target,
            amount=amount,
            summary=summary,
            apply_method=apply_method,
            apply_start=start,
            apply_end=end,
            deadline=deadline,
            status=normalize.recruit_status(start, end),
            views=detail.views or entry.views,
            posted_at=posted_iso,
            author=detail.author or entry.author,
            attachments=[{"name": a.name, "url": a.url} for a in detail.attachments],
            updated_at=posted_iso,
            extra=extra,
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
            entries = self.entries(page)
            if not entries:
                break
            for entry in entries:
                if entry.ntt_sn in seen:
                    continue
                if self.source.title_keywords and not any(word in entry.title for word in self.source.title_keywords):
                    continue
                seen.add(entry.ntt_sn)
                detail = Detail()
                if with_detail:
                    try:
                        detail = self.detail(entry.ntt_sn)
                    except Exception as error:  # noqa: BLE001 - 한 글의 상세가 막혀도 목록은 살린다
                        detail = Detail()
                        # 이유까지 남긴다 — 2026-12-05 부산 pen_hr 3건이 "상세 실패: ApiError"만 남겨
                        # 4xx/5xx/타임아웃 중 무엇이었는지 알 수 없었다(다음날 재현되지 않아 진단 불가)
                        entry.note = f"상세 실패: {type(error).__name__}: {str(error)[:160]}"
                program = self.to_program(entry, detail)
                if detail.title == "" and entry.note:
                    program.extra["detail_warning"] = entry.note
                out.append(program)
                if progress:
                    progress(program, {"name": program.name, "chars": len(program.attachment_text)})
                if limit and len(out) >= limit:
                    return out
        return out


# ── 본문에서 값 뽑기 (1차) ────────────────────────────────────

_AMOUNT = re.compile(
    r"(?:지원\s*금액|지원\s*한도|복지\s*점수|지원\s*내용|한도|금액)\s*[:：]?\s*([^\n]{2,80})"
)
_TARGET = re.compile(r"(?:지원\s*대상|적용\s*대상|대상자|신청\s*대상|대상)\s*[:：]\s*([^\n]{2,100})")
_CONTACT = re.compile(r"(?:문의\s*처?|담당\s*부서|담당자|연락처)\s*[:：]?\s*([^\n]{2,80})")
# 문의처로 볼 수 없는 캡처 — "…로 문의하시기 바랍니다."의 "하시기 바랍니다." 같은 문장 조각
# (2026-12-21: 1186900 문의가 "하시기 바랍니다."로 저장됐다)
_CONTACT_PROSE_HEAD = re.compile(r"^(?:하시|주시|하여|해\s|하도록|바랍니다|바라)")
_CONTACT_PROSE_TAIL = re.compile(r"(?:하시기|주시기|바랍니다|바라며|입니다|합니다|됩니다|있습니다|같습니다)\.?\s*$")
# 진짜 문의처의 표식 — 전화번호·이메일·☎ 또는 부서 낱말
_CONTACT_EVIDENCE = re.compile(
    r"\d{2,4}\s*[-.)]\s*\d{2,4}\s*[-.)]\s*\d{4}"
    r"|\d{4}\s*[-)]\s*\d{4}"
    r"|☎|☏|@"
    r"|[가-힣]{2,}(?:과|팀|실|부|센터|국|청|관|원|학과|사무국|본부|법인|재단|위원회|연구원|진흥원|공단|협회|학교)"
)


def _valid_contact(value: str) -> bool:
    text = (value or "").strip()
    if not text:
        return False
    if _CONTACT_PROSE_HEAD.match(text) or _CONTACT_PROSE_TAIL.search(text):
        return False
    return bool(_CONTACT_EVIDENCE.search(text))
_APPLY = re.compile(r"(?:신청\s*방법|접수\s*방법|제출\s*방법|청구\s*방법)\s*[:：]?\s*([^\n]{2,100})")


def _first(pattern: re.Pattern[str], text: str) -> str:
    match = pattern.search(text or "")
    return normalize.clean(match.group(1))[:120] if match else ""


def extract_amount(text: str) -> str:
    return _first(_AMOUNT, text)


def extract_target(text: str) -> str:
    return _first(_TARGET, text)


def extract_contact(text: str) -> str:
    for match in _CONTACT.finditer(text or ""):
        value = normalize.clean(match.group(1))[:120]
        if _valid_contact(value):
            return value
    return ""


def extract_apply_method(text: str) -> str:
    """본문 라벨(`신청 방법`·`청구 방법` …) 뒤 값 — 조사로 시작하는 문장 꼬리는 건너뛴다.

    2027-01-01 pen_welfare:1162036: "청구 방법을 붙임과 같이 안내드리니…" 에서 라벨 뒤를 그대로 잘라
    "을 붙임과 같이…" 가 신청방법으로 저장됐다. 같은 본문에 제대로 된 라벨이 뒤에 있으면 그것을 쓴다.
    """
    for match in _APPLY.finditer(text or ""):
        value = normalize.sane_apply_method(normalize.clean(match.group(1))[:120])
        if value:
            return value
    return ""
