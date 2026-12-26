"""교직원 실제 후기·신청 팁 — 네이버 블로그 검색 → 글 읽기 → 1인칭 각색.

무엇을 하는가
  1) 주제(맞춤형 복지포인트·단체보험·장기재직휴가·학습휴가·연가·육아시간·기간제교원)마다 검색어 3개로
     네이버 블로그 글을 모은다.
  2) 글을 **실제로 열어** 본문을 받는다. 협찬·광고·2년 넘은 글·공식/언론 사이트·본문이 짧은 글은 버린다.
  3) 본문에서 **경험 문장**만 골라 교직원 1인칭 말투(해요체·반말·음슴체)로 새로 쓴다.
     복지모아(gov_project)의 후기 수집 구조를 참고하되, 교원모아는 화면에 출처·"블로그 요약" 티가
     남지 않도록 **문장을 옮겨 적지 않고 다시 쓴다**(validate_tip 이 원문과 같은 문장을 잡아낸다).

왜 규칙으로도 쓰나
  수집은 매일 도는 파이프라인이라 키가 없거나 AI 단계가 밀려도 게시가 멈추면 안 된다.
  그래서 `rewrite_tip()` 은 결정적(같은 입력 → 같은 출력)으로 1차 각색을 만들고,
  AI 2차 가공(스케줄 작업)이 같은 JSON 모양에 `confidence: "ai"` 로 더 자연스러운 글을 덮어쓴다.
  어느 쪽이든 `validate_tip()` 을 통과해야 DB 에 들어간다.

키: NAVER_SEARCH_CLIENT_ID / NAVER_SEARCH_CLIENT_SECRET
  **NAVER API HUB**(네이버클라우드 콘솔 → Application Services → NAVER API HUB → Application 등록)의
  Client ID / Secret 이다. developers.naver.com 의 네이버 로그인 키로는 호출되지 않는다.
  키가 없으면 `search_blog()` 가 ReviewError 를 내고, CLI 는 후보 없이 끝난다(수집·게시는 계속).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html as html_lib
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any, Iterable
from urllib.parse import parse_qs, urlparse

from . import config, http

BLOG_API = "https://naverapihub.apigw.ntruss.com/search/v1/blog"
# NAVER API HUB 검색 API 스펙 변경(2027-01-25 16:00 KST): display 최대 20 (넘으면 오류) · start 최대 181 · total 최대 200 · sort=date 없음.
# 일 5,000건 · 초당 20건. start 는 쓰지 않고 sort 는 "sim"(기본)만 보낸다.
MAX_DISPLAY = 20
AUTH_ID_HEADER = "X-NCP-APIGW-API-KEY-ID"
AUTH_SECRET_HEADER = "X-NCP-APIGW-API-KEY"
WEB_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
MAX_AGE_DAYS = 730  # 최근 2년 글만 — 제도가 바뀐 뒤의 경험만 남긴다
# 공고 연결·주제 판단에 보는 첨부 분량 — 전문을 저장하기 전 스냅샷이 담던 만큼(2,500자)만 봐서 연결 결과가 그대로다
PROGRAM_CHARS = 2_500

TAG_RE = re.compile(r"<[^>]+>")
SPONSOR_RE = re.compile(
    r"협찬|체험단|원고료|소정의\s*(수수료|원고료|대가)|제공\s*받(아|았)|광고\s*(입니다|성|글)|"
    r"유료\s*광고|제휴\s*(링크|마케팅)|파트너스\s*활동|쿠팡\s*파트너스|행정사|대행\s*(서비스|업체)"
)
EXPERIENCE_RE = re.compile(
    r"신청했|신청해\s*봤|접수했|제출했|받았|입금|지급\s*됐|지급받|승인|결재|청구|서류\s*(준비|제출|챙)|"
    r"방문했|다녀왔|심사|결과\s*(나왔|받)|보완|반려|로그인|눌렀|문의했|전화했|걸렸|처리됐|됐어요|됐습니다"
)
OFFICIAL_HOST_RE = re.compile(
    r"\.(go|or)\.kr$|(^|\.)(news|press|korea)\.|newsis|yonhap|mk\.co\.kr|hankyung|chosun|joongang|donga"
)
# 화면에 남으면 "블로그 요약" 티가 나는 말 — 각색 결과에서 지운다
BLOG_TRACE_RE = re.compile(
    r"블로그|포스팅|포스트|이웃\s*추가|구독|공감|댓글|스크랩|퍼왔|요약|정리해\s*봤|알려\s*드릴|"
    r"네이버|티스토리|브런치|출처|링크|http|www\.|쿠팡|배너|광고|공유해"
)
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF★☆♥♡]")


# ── 어미 사전 (2026-12-04) ───────────────────────────────────
# 왜 사전인가
#  규칙으로 다시 쓴 글은 문장을 버리거나 끝만 바꾸는데, 원문에 이미 깨진 어미가 있으면 그대로 남는다.
#  2026-12-04 라이브에 "차감되지 않어요" 처럼 오탈자가 붙은 팁이 그대로 게시됐다. 자주 나오는
#  것만 표로 두고, 새 유형이 보이면 여기에 한 줄 더한다(테스트 test_endings_are_caught).
BAD_ENDINGS: tuple[tuple[str, str], ...] = (
    ("않어요", "않아요"),
    ("않어서", "않아서"),
    ("되요", "돼요"),
    ("됬", "됐"),
    ("됀", "된"),
    ("했슴", "했음"),
    ("습니당", "습니다"),
    ("임다", "입니다"),
    ("엇어요", "었어요"),
    ("그랫", "그랬"),
)
# 기사·보도문을 그대로 옮긴 티 — 음슴체 끝에 붙으면 경험담이 아니라 전언이다
NEWS_STYLE_RE = re.compile(
    r"(?:지목|지적|밝혀|전해|강조|나타났|드러났|분석|발표|보도|평가|요구|촉구|언급|설명|예상|확인|결정|선정|추진|조성|마련|운영)됐음"
)


class ReviewError(RuntimeError):
    pass


# ── 주제 ─────────────────────────────────────────────────────
@dataclass(frozen=True)
class ReviewTopic:
    code: str
    label: str
    # 검색어 — 실제 교직원이 쓰는 말로 만든다("복지포인트 신청" 등)
    queries: tuple[str, ...]
    # 수집한 공고와 이어 붙일 때 쓰는 낱말 (공고 제목·본문에 이 말이 있어야 연결)
    program_keywords: tuple[str, ...]
    # 본문에서 이 주제의 경험 문장을 고를 때 쓰는 낱말
    hints: tuple[str, ...]


TOPICS: tuple[ReviewTopic, ...] = (
    ReviewTopic(
        code="welfare-points",
        label="맞춤형복지 점수",
        queries=("교직원 맞춤형복지 포인트 신청 후기", "교육청 맞춤형복지 점수 사용 후기", "복지포인트 사용해봤어요 교사"),
        program_keywords=("맞춤형복지", "복지점수", "복지포인트", "자율항목"),
        hints=("복지점수", "포인트", "자율항목", "청구", "결제", "온누리", "사용"),
    ),
    ReviewTopic(
        code="group-insurance",
        label="단체보험 청구",
        queries=("교직원 단체보험 청구 후기", "교육청 단체보험 실손 청구 서류", "공무원 단체보험 청구해봤어요"),
        program_keywords=("단체보험", "실손", "의료비보장", "보험금"),
        hints=("단체보험", "실손", "청구", "보험금", "진단서", "영수증", "입원"),
    ),
    ReviewTopic(
        code="long-service-leave",
        label="장기재직휴가",
        queries=("장기재직휴가 사용 후기 교사", "교육청 장기재직휴가 신청 방법", "장기재직휴가 다녀왔어요"),
        program_keywords=("장기재직휴가", "장기재직", "재직휴가"),
        hints=("장기재직휴가", "휴가", "신청", "일수", "근속", "결재", "여행"),
    ),
    ReviewTopic(
        code="study-leave",
        label="학습휴가",
        queries=("학습휴가 사용 후기 교사", "지방공무원 학습휴가 신청", "학습휴가 다녀온 후기"),
        program_keywords=("학습휴가", "자기개발휴가", "연수휴가"),
        hints=("학습휴가", "신청", "연수", "경비", "일수", "결재", "다녀"),
    ),
    ReviewTopic(
        code="annual-leave",
        label="연가·연가보상",
        queries=("교사 연가 사용 후기", "교육청 연가보상비 받아봤어요", "연가 신청 방법 교직원"),
        program_keywords=("연가", "연가보상", "복무"),
        hints=("연가", "보상", "일수", "신청", "결재", "사용"),
    ),
    ReviewTopic(
        code="childcare-hours",
        label="육아시간",
        queries=("교사 육아시간 사용 후기", "교육청 육아시간 신청 방법", "육아시간 2시간 사용해봤어요"),
        program_keywords=("육아시간", "육아휴직", "모성보호"),
        hints=("육아시간", "신청", "2시간", "자녀", "8세", "결재", "사용"),
    ),
    ReviewTopic(
        code="fixed-term",
        label="기간제교원 복지",
        queries=("기간제교사 맞춤형복지 후기", "기간제교원 복지포인트 신청", "기간제교사 단체보험"),
        program_keywords=("기간제", "기간제교원", "계약제"),
        hints=("기간제", "계약", "복지", "포인트", "보험", "신청"),
    ),
)


def topic_of(code: str) -> ReviewTopic:
    for topic in TOPICS:
        if topic.code == code:
            return topic
    raise KeyError(f"모르는 주제입니다: {code} (가능: {', '.join(t.code for t in TOPICS)})")


# 각 주제를 가리키는 제도 이름 — "다른 주제 이야기가 섞였는가"를 문장 단위로 보는 데 쓴다.
# 공고문·블로그는 복무 지침 하나에 연가·육아휴직·장기재직이 다 적혀 있어서, 첨부 낱말만 보고
# 공고와 팁을 이어 붙이면 장기재직휴가 공고 밑에 연가·배우자 출산휴가 팁이 달린다(2026-12-13
# pen-hr-1180538). program_keywords 는 공고 연결용이라 넓고(복무·휴가), 여기에는 제도 이름만 둔다.
TOPIC_MARKERS: dict[str, tuple[str, ...]] = {
    "welfare-points": ("맞춤형복지", "복지점수", "복지포인트", "자율항목"),
    "group-insurance": ("단체보험", "실손", "보험금"),
    "long-service-leave": ("장기재직", "재직휴가"),
    "study-leave": ("학습휴가", "자기개발휴가", "연수휴가"),
    "annual-leave": ("연가", "연가보상"),
    "childcare-hours": ("육아시간", "육아휴직", "배우자 출산휴가", "출산휴가", "모성보호"),
    "fixed-term": ("기간제교원", "기간제교사", "계약제교원"),
}


def _markers(topic: ReviewTopic) -> tuple[str, ...]:
    return TOPIC_MARKERS.get(topic.code) or topic.program_keywords


def other_topic_terms(topic: ReviewTopic) -> tuple[str, ...]:
    """이 주제가 아닌 다른 제도의 이름 — 겹치는 낱말은 뺀다."""
    own = set(_markers(topic))
    out: list[str] = []
    for other in TOPICS:
        if other.code == topic.code:
            continue
        for word in _markers(other):
            if word not in own and word not in out:
                out.append(word)
    return tuple(out)


def off_topic(sentence: str, topic: ReviewTopic) -> str | None:
    """문장이 **다른 제도** 이야기인가 — 맞으면 그 낱말을 돌려준다.

    이 주제 낱말이 한 번이라도 있으면 그 문장은 이 주제 이야기로 본다(예: "학습휴가는 연가 일수에서
    차감되지 않아요" 는 학습휴가 팁에 맞는 문장이다). 둘 다 없거나 이 주제 낱말만 있으면 통과.
    """
    if any(word in sentence for word in _markers(topic)):
        return None
    return next((word for word in other_topic_terms(topic) if word in sentence), None)


# ── 검색 ─────────────────────────────────────────────────────
def _credentials() -> tuple[str, str]:
    cid = config.get("NAVER_SEARCH_CLIENT_ID")
    secret = config.get("NAVER_SEARCH_CLIENT_SECRET")
    if not cid or not secret:
        raise ReviewError(
            "네이버 검색 API 키가 없습니다 — NAVER_SEARCH_CLIENT_ID / NAVER_SEARCH_CLIENT_SECRET "
            "(네이버클라우드 콘솔 → NAVER API HUB → Application 등록 → 인증 정보)"
        )
    return cid, secret


def clean_title(raw: str) -> str:
    return html_lib.unescape(TAG_RE.sub("", raw or "")).strip()


def search_blog(query: str, display: int = 10, sort: str = "sim") -> list[dict[str, Any]]:
    """네이버 블로그 검색 — title, link, description, blogger, postdate(YYYYMMDD)."""
    cid, secret = _credentials()
    if sort != "sim":
        sort = "sim"  # sort=date 는 2027-01-25 부터 없다 — 정확도순(sim)만 보낸다
    data = http.get_json(
        BLOG_API,
        {"query": query, "display": max(1, min(display, MAX_DISPLAY)), "sort": sort, "format": "json"},
        headers={AUTH_ID_HEADER: cid, AUTH_SECRET_HEADER: secret},
        timeout=20,
    )
    items = (data or {}).get("items") or [] if isinstance(data, dict) else []
    return [
        {
            "title": clean_title(it.get("title", "")),
            "link": it.get("link", ""),
            "description": clean_title(it.get("description", "")),
            "blogger": it.get("bloggername", ""),
            "postdate": it.get("postdate", ""),
        }
        for it in items
    ]


def mobile_url(link: str) -> str:
    """블로그 글 주소 → 모바일 주소(PC 판은 본문이 iframe 이라 글자가 없다). 다른 사이트는 그대로."""
    try:
        u = urlparse(link)
    except ValueError:
        return link
    if u.netloc.lower() in ("blog.naver.com", "m.blog.naver.com"):
        m = re.match(r"^/([A-Za-z0-9_.-]+)/(\d+)/?$", u.path)
        if m:
            return f"https://m.blog.naver.com/{m.group(1)}/{m.group(2)}"
        q = parse_qs(u.query)
        bid, log = (q.get("blogId") or [""])[0], (q.get("logNo") or [""])[0]
        if bid and log:
            return f"https://m.blog.naver.com/{bid}/{log}"
    return link


def site_name(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if host.endswith("blog.naver.com"):
        return "네이버 블로그"
    if host.endswith("tistory.com"):
        return "티스토리"
    if host.endswith("brunch.co.kr"):
        return "브런치"
    return host.removeprefix("www.")


# ── 본문 읽기 ─────────────────────────────────────────────────
_CONTAINERS = (
    ("class", "se-main-container"),
    ("id", "postViewArea"),
    ("class", "post_ct"),
    ("class", "article_view"),
    ("class", "entry-content"),
    ("tag", "article"),
)
_SKIP = {"script", "style", "noscript", "svg", "iframe", "button"}
_VOID = {"br", "img", "hr", "input", "meta", "link", "source", "wbr", "col", "area", "base", "embed", "param", "track"}


class _Extractor(HTMLParser):
    def __init__(self, kind: str, value: str):
        super().__init__(convert_charrefs=True)
        self.kind, self.value = kind, value
        self.depth = 0
        self.skip = 0
        self.parts: list[str] = []
        self.found = False

    def _match(self, tag: str, attrs: list[tuple[str, str | None]]) -> bool:
        if self.kind == "tag":
            return tag == self.value
        a = dict(attrs)
        if self.kind == "id":
            return a.get("id") == self.value
        return self.value in (a.get("class") or "").split()

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self.skip += 1
            return
        if self.depth == 0 and not self.found and self._match(tag, attrs):
            self.found = True
            self.depth = 1
            return
        if self.depth > 0:
            if tag in ("p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr"):
                self.parts.append("\n")
            if tag not in _VOID:
                self.depth += 1

    def handle_endtag(self, tag):
        if tag in _SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if self.depth > 0 and tag not in _VOID:
            self.depth -= 1
            if self.depth == 0:
                self.depth = -1

    def handle_data(self, data):
        if self.depth > 0 and not self.skip:
            self.parts.append(data)


def extract_text(page: str) -> str:
    for kind, value in _CONTAINERS:
        p = _Extractor(kind, value)
        p.feed(page)
        if p.found and "".join(p.parts).strip():
            return tidy("".join(p.parts))
    p = _Extractor("tag", "body")
    p.feed(page)
    return tidy("".join(p.parts))


def tidy(text: str) -> str:
    text = html_lib.unescape(text or "").replace("\u200b", "").replace("\xa0", " ")
    text = EMOJI_RE.sub("", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text)
    return text.strip()


def fetch_post(url: str, *, max_chars: int = 3500, timeout: float = 20) -> dict[str, Any]:
    target = mobile_url(url)
    try:
        page = http.get_text(target, timeout=timeout, headers={"User-Agent": WEB_UA})
    except Exception as error:  # noqa: BLE001 - 글 하나 못 여는 것은 실패가 아니다
        return {"url": target, "text": "", "chars": 0, "error": f"{type(error).__name__}"}
    text = extract_text(page)
    return {"url": target, "text": text[:max_chars], "chars": len(text)}


# ── 거르기 ───────────────────────────────────────────────────
def post_date(value: str) -> dt.date | None:
    try:
        return dt.datetime.strptime(value, "%Y%m%d").date()
    except (TypeError, ValueError):
        return None


def relevant(topic: ReviewTopic, title: str, text: str) -> bool:
    """이 글이 주제 이야기인가 — 주제의 **핵심 낱말**이 제목·본문에 있어야 한다.

    2026-12-04 이전에는 hints(복지·신청 같은 넓은 낱말) 하나만 걸려도 통과시켜,
    '건강가정사 자격 취득방법' 글을 기간제교원 공고에 붙였다. 핵심 낱말(program_keywords)로
    좁혀야 건강가정사 글(복지·신청이라는 낱말은 있음)처럼 결이 다른 글이 걸러진다.
    """
    blob = f"{title}\n{text}"
    return any(word in blob for word in topic.program_keywords)


def topic_hits(topic: ReviewTopic, title: str, text: str) -> list[str]:
    """원문에 나온 주제 핵심 낱말 — 비어 있으면 주제와 무관한 글이다."""
    blob = f"{title}\n{text}"
    return [word for word in topic.program_keywords if word in blob]


def classify(item: dict[str, Any], text: str, *, today: dt.date | None = None, topic: ReviewTopic | None = None) -> dict[str, Any]:
    """버릴 글인지 — 사유가 있으면 excluded_reason."""
    today = today or dt.date.today()
    reasons: list[str] = []
    if OFFICIAL_HOST_RE.search(urlparse(item.get("link", "")).netloc.lower()):
        reasons.append("공식·언론 사이트")
    date = post_date(item.get("postdate", ""))
    if date and (today - date).days > MAX_AGE_DAYS:
        reasons.append(f"2년 넘은 글 ({date.isoformat()})")
    blob = f"{item.get('title', '')}\n{item.get('description', '')}\n{text}"
    if SPONSOR_RE.search(blob):
        reasons.append("협찬·홍보 표현")
    if text and len(text) < 200:
        reasons.append("본문이 너무 짧음")
    if topic and text and not relevant(topic, item.get("title", ""), text):
        reasons.append("주제와 무관")
    return {
        "date": date.isoformat() if date else "",
        "experience": bool(EXPERIENCE_RE.search(blob)),
        "excluded_reason": " / ".join(reasons) if reasons else None,
    }


# ── 1인칭 각색 ───────────────────────────────────────────────
_VOICES = ("해요체", "반말", "음슴체")
_OPENINGS = {
    "해요체": (
        "{topic}, 직접 챙기다 보니 알게 된 것들이에요.",
        "{topic} 때문에 알아보다가 정리해 둔 이야기예요.",
        "{topic}, 처음엔 헷갈렸는데 한 번 해보니 요령이 생겼어요.",
    ),
    "반말": (
        "{topic} 하면서 겪은 걸 적어 둔다.",
        "{topic} 알아보다가 알게 된 것들.",
        "{topic}, 처음엔 막막했는데 해보니 별거 아니더라.",
    ),
    "음슴체": (
        "{topic} 하면서 알게 된 점 정리함.",
        "{topic} 때문에 찾아본 것들 적어둠.",
        "{topic}, 해보니 요령 생김.",
    ),
}
_CLOSINGS = {
    # 한 화면에 여러 팁이 붙으므로 문장을 하나만 두지 않는다 — 세 글의 끝이 같으면 템플릿 티가 난다
    # (2026-12-13 pen-hr-1180538 팁 3건이 모두 같은 문장으로 끝났다). seed 로 고른다.
    "해요체": (
        "금액이나 기한은 공고문을 한 번 더 확인하는 게 안전해요.",
        "숫자는 소속 교육청 안내와 공고문에서 한 번 더 확인해 두세요.",
        "일정·서류는 원문 공고로 마지막에 한 번 더 맞춰 봤어요.",
    ),
    "반말": (
        "금액·기한은 공고문 한 번 더 보는 게 안전하다.",
        "숫자는 소속 교육청 안내와 공고문에서 한 번 더 보는 게 좋다.",
        "일정·서류는 원문 공고와 마지막에 한 번 더 맞춰 봤다.",
    ),
    "음슴체": (
        "금액·기한은 공고문 재확인 권장.",
        "숫자는 소속 교육청 안내와 공고문으로 한 번 더 확인함.",
        "일정·서류는 원문 공고와 마지막에 맞춰 봄.",
    ),
}
_DROP_LINE = re.compile(
    r"안녕하세요|반갑습니다|오늘은|이번에는|지금부터|함께 알아|알려드릴|정리해\s*보|포스팅|블로그|"
    r"구독|이웃|공감|댓글|스크랩|출처|링크|http|카테고리|방문|감사합니다|다음\s*글|이전\s*글|"
    r"공유|배너|광고|협찬|제공받|쿠팡|파트너스|사진|이미지|영상"
)
# 경험을 말하는 문장 표시
_EXPERIENCE = re.compile(
    r"신청|접수|제출|결재|승인|청구|지급|받았|받은|됐|되더|걸렸|다녀|방문|문의|전화|로그인|눌렀|"
    r"처리|서류|준비|확인|사용|결제|취소|반려|보완"
)
# 안내문(2인칭) — 경험이 아니라 설명이라 뺀다
_GUIDE = re.compile(r"(하세요|하십시오|하시면|하셔야|됩니다|합니다|입니다)\s*[.!]?$|^※|^[-•·]")
# 규정·안내 문장의 끝 — 경험 동사가 없으면 경험담이 아니다("청구해야 하고 … 않는다고 합니다")
_RULE_END = re.compile(r"(합니다|됩니다|입니다|하라고\s*합니다|한다고\s*합니다|해야\s*합니다|하여야\s*합니다)[.!]?$")
_PAST_EXPERIENCE = re.compile(r"(받았|했|갔|봤|챙겼|냈|왔|줬|됐|었|았|더라|더군)")
# 문두 접속부사 — 원문 문장을 이어 붙일 때 첫머리에 남는 말. 문장이 이것으로 시작하면 앞 문장을 그대로 이은 티가 난다
#   (2026-12-26 육아시간 팁: "따라서 초등학교 3학년에 진학했더라도 … 사용할 수 있더라.")
_LEADING_CONJUNCTION = re.compile(r"^(?:따라서|그래서|그러나|하지만|또한|다만|즉|그리고|그런데|그렇지만|그러므로|한편)\s*,?\s*")
_EDGE_PUNCT = " \t.,!?~·…\"'“”‘’()[]"


def _strip_sentence_edges(sentence: str) -> str:
    """문장 양끝의 구두점과 문두 접속부사를 걷어 낸다 — 접속부사만 붙여 옮긴 문장도 원문과 비교되게(2026-12-26)."""
    s = sentence.strip().strip(_EDGE_PUNCT).strip()
    s = _LEADING_CONJUNCTION.sub("", s).strip()
    return s.strip(_EDGE_PUNCT).strip()


def conjunction_problems(body: str) -> list[str]:
    """문장이 접속부사로 시작하는가 — 앞 문장을 그대로 이어 붙인 문장(2026-12-26)."""
    for sentence in re.split(r"(?<=[.!?])\s+|\n", body):
        found = _LEADING_CONJUNCTION.match(sentence.strip())
        if found:
            return [f"문장이 접속부사로 시작함 ('{found.group(0).strip()}') — 앞 문장을 이어 붙인 말투"]
    return []


def _sentences(text: str) -> list[str]:
    text = re.sub(r"\n{2,}", "\n", text)
    pieces: list[str] = []
    for line in text.split("\n"):
        line = line.strip()
        if not line or len(line) < 8 or _DROP_LINE.search(line):
            continue
        for sentence in re.split(r"(?<=[.!?。])\s+|(?<=다\.)\s*", line):
            sentence = sentence.strip(" -–—•·\t")
            # 문두 접속부사는 떼고 고른다 — 팁 본문이 "따라서 …"로 시작하지 않게 (2026-12-26)
            sentence = _LEADING_CONJUNCTION.sub("", sentence).strip()
            if len(sentence) >= 12:
                pieces.append(sentence)
    return pieces


def _score(sentence: str, topic: ReviewTopic) -> int:
    # 규정·안내 문장은 경험담이 아니다 — "…합니다" 로 끝나고 경험 동사가 없으면 버린다
    if _RULE_END.search(sentence) and not _PAST_EXPERIENCE.search(sentence):
        return -5
    score = 0
    if _EXPERIENCE.search(sentence):
        score += 3
    score += sum(2 for hint in topic.hints if hint in sentence)
    if re.search(r"\d", sentence):
        score += 1
    if re.search(r"(저는|제가|나는|내가|제 |저희)", sentence):
        score += 2
    if _GUIDE.search(sentence):
        score -= 2
    if len(sentence) > 130:
        score -= 1
    return score


# 서술형 어미 → 말투. 확실한 것만 바꾸고, 모르는 어미는 문장을 버린다(깨진 한국어를 내보내지 않는다).
_END_MAP = {
    "해요체": {
        "했습니다": "했어요", "받았습니다": "받았어요", "았습니다": "았어요", "었습니다": "었어요",
        "였습니다": "였어요", "봤습니다": "봤어요", "줬습니다": "줬어요", "냈습니다": "냈어요",
        "갔습니다": "갔어요", "왔습니다": "왔어요", "챘습니다": "챘어요", "렸습니다": "렸어요",
        "됩니다": "돼요", "합니다": "해요", "입니다": "이에요",
        "있습니다": "있어요", "없습니다": "없어요", "습니다": "어요",
        "한다": "해요", "된다": "돼요", "있다": "있어요", "없다": "없어요",
        "았다": "았어요", "었다": "었어요", "였다": "였어요",
    },
    "반말": {
        "했습니다": "했더라", "받았습니다": "받았더라", "았습니다": "았더라", "었습니다": "었더라",
        "였습니다": "였더라", "봤습니다": "봤더라", "줬습니다": "줬더라", "냈습니다": "냈더라",
        "갔습니다": "갔더라", "왔습니다": "왔더라", "챘습니다": "챘더라", "렸습니다": "렸더라",
        "됩니다": "되더라", "합니다": "하더라", "입니다": "이더라",
        "있습니다": "있더라", "없습니다": "없더라", "습니다": "더라",
        "한다": "하더라", "된다": "되더라", "있다": "있더라", "없다": "없더라",
        "았다": "았더라", "었다": "었더라", "였다": "였더라",
    },
    "음슴체": {
        "했습니다": "했음", "받았습니다": "받았음", "았습니다": "았음", "었습니다": "었음",
        "였습니다": "였음", "봤습니다": "봤음", "줬습니다": "줬음", "냈습니다": "냈음",
        "갔습니다": "갔음", "왔습니다": "왔음", "챘습니다": "챘음", "렸습니다": "렸음",
        "됩니다": "됨", "합니다": "함", "입니다": "임",
        "있습니다": "있음", "없습니다": "없음", "습니다": "음",
        "한다": "함", "된다": "됨", "있다": "있음", "없다": "없음",
        "았다": "았음", "었다": "었음", "였다": "였음",
    },
}


def _has_batchim(char: str) -> bool:
    return 0xAC00 <= ord(char) <= 0xD7A3 and (ord(char) - 0xAC00) % 28 != 0


def _to_voice(sentence: str, voice: str) -> str | None:
    """문장 끝을 고른 말투로 바꾼다 — 모르는 어미면 None(그 문장은 버린다)."""
    s = sentence.strip().rstrip(" .!?")
    s = re.sub(r"^(신청자는|교사는|교직원은|사용자는)\s*", "저는 ", s)
    s = re.sub(r"(하시면 됩니다|하면 됩니다|하시면 돼요)", "했어요", s)
    s = re.sub(r"(받으실 수 있습니다|받을 수 있습니다)", "받았어요", s)
    # 블로그 글은 이미 해요체인 경우가 많다 — 그대로 쓰거나 말투만 바꾼다
    if s.endswith(("어요", "예요", "이에요", "더라고요", "거든요", "네요", "죠")):
        if voice == "해요체":
            # 원문이 이미 해요체다 — 그대로 두면 옮겨 적은 글이 되므로 경험 동사는 '더라고요'로 살짝 돌린다
            if re.search(r"(했|봤|받았|됐|었|았|주셨|갔|왔|냈|챘|렸|겼)어요$", s):
                return s[: -len("어요")] + "더라고요."
            return s + "."
        if voice == "반말":
            s = re.sub(r"(어요|더라고요|거든요|네요|죠)$", "더라", s)
            return re.sub(r"(예요|이에요)$", "이더라", s) + "."
        s = re.sub(r"(어요|더라고요|거든요|네요|죠)$", "음", s)
        return re.sub(r"(예요|이에요)$", "임", s) + "."
    table = _END_MAP[voice]
    for ending in sorted(table, key=len, reverse=True):
        if not s.endswith(ending):
            continue
        stem = s[: -len(ending)]
        if ending == "습니다":
            # '습니다'는 받침 있는 어간에 붙는다 — 어간이 남아 뜻이 살 경우만 바꾼다
            if not stem or not _has_batchim(stem[-1]):
                return None
            return stem + {"해요체": "어요.", "반말": "더라.", "음슴체": "음."}[voice]
        return stem + table[ending] + "."
    return None


def _key(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()


def source_key(url: str) -> str:
    return hashlib.sha1(mobile_url(url).encode("utf-8")).hexdigest()[:16]


def rewrite_tip(text: str, topic: ReviewTopic, *, seed: str = "", max_chars: int = 480) -> dict[str, Any]:
    """블로그 본문 → 교직원 1인칭 팁. 문장을 옮기지 않고 경험만 골라 다시 쓴다."""
    digest = _key(seed or text[:80], topic.code)
    # 원문이 이미 해요체면 해요체를 고르지 않는다 — 끝만 그대로 두면 "원문 그대로"가 된다
    source_polite = len(re.findall(r"(어요|예요|이에요)[.!]?", text))
    voices = tuple(v for v in _VOICES if v != "해요체") if source_polite >= 2 else _VOICES
    voice = voices[int(digest[:2], 16) % len(voices)]
    openings = _OPENINGS[voice]
    opening = openings[int(digest[2:4], 16) % len(openings)].format(topic=topic.label)

    candidates = _sentences(text)
    ranked = sorted(
        ((_score(sentence, topic), index, sentence) for index, sentence in enumerate(candidates)),
        key=lambda row: (-row[0], row[1]),
    )
    picked: list[tuple[int, str]] = []
    for score, index, sentence in ranked:
        if score < 2:
            continue
        # 다른 제도 이야기(배우자 출산휴가·연가…)가 섞인 문장은 버린다 — 복무 지침 하나에 여러
        # 제도가 같이 적혀 있어서 점수만 보면 걸러지지 않는다(2026-12-13 장기재직휴가 팁).
        if off_topic(sentence, topic):
            continue
        if any(sentence[:24] == other[:24] for _, other in picked):
            continue
        picked.append((index, sentence))
        if len(picked) >= 3:
            break
    picked.sort()

    lines = [converted for _, sentence in picked if (converted := _to_voice(sentence, voice))]
    body = " ".join(lines)
    if len(body) > max_chars - 60:
        body = body[: max_chars - 60].rsplit(" ", 1)[0] + "."
    closings = _CLOSINGS[voice]
    closing = closings[int(digest[8:10] or "0", 16) % len(closings)]
    body = f"{opening} {body} {closing}".strip()
    body = re.sub(r"\s{2,}", " ", body)

    headline = _headline(topic, lines, digest)
    return {
        "topic": topic.code,
        "kind": "tip",
        "voice": voice,
        "headline": headline,
        "body": body,
        "confidence": "rule",
    }


_HEADLINE_TEMPLATES = (
    "{label} — 직접 해보고 남긴 팁",
    "{label} — 신청할 때 챙긴 것",
    "{label} — 해보니 이렇더라",
    "{label} — 서류부터 확인",
    "{label} — 절차 한 번에 정리",
    "{label} — 준비서류와 순서",
    "{label} — 처음 신청하는 사람에게",
    "{label} — 신청 전에 알았으면",
)

# 본문에 이런 낱말이 있으면 제목도 그 이야기로 만든다 — 같은 주제 글끼리 제목이 겁치지 않게(2026-12-04)
_HEADLINE_HINTS: tuple[tuple[str, str], ...] = (
    ("결재", "{label} — 결재선부터 확인"),
    ("서류", "{label} — 서류는 이렇게 챙겼어요"),
    ("일수", "{label} — 일수 계산이 관건"),
    ("거절", "{label} — 반려됐을 때 다시 낸 방법"),
    ("반려", "{label} — 반려됐을 때 다시 낸 방법"),
    ("문의", "{label} — 담당자에게 물어본 것"),
    ("기한", "{label} — 기한 놓치지 않으려고"),
    ("포인트", "{label} — 포인트 쓰는 순서"),
    ("보험금", "{label} — 보험금 받기까지"),
)


def _headline(topic: ReviewTopic, lines: list[str], digest: str = "") -> str:
    """제목 한 줄 — 원문 문장을 잘라 쓰지 않는다. 숫자 근거가 있으면 그것을 살린다."""
    blob = " ".join(lines)
    figure = re.search(r"\d[\d,]*\s*(?:만원|원|점|일|개월|주)", blob)
    if figure:
        return f"{topic.label} — {figure.group(0)} 이야기"[:60]
    hinted = [(index, text) for index, (word, text) in enumerate(_HEADLINE_HINTS) if word in blob]
    if hinted:
        index, template = hinted[int(digest[6:8] or "0", 16) % len(hinted)]
        return template.format(label=topic.label)[:60]
    index = int(digest[4:6] or "0", 16) % len(_HEADLINE_TEMPLATES) if digest else 0
    return _HEADLINE_TEMPLATES[index].format(label=topic.label)[:60]


# ── 검증 ─────────────────────────────────────────────────────
def ending_problems(headline: str, body: str) -> list[str]:
    """어미 사전 검사 — 오탈자·깨진 어미·기사체 전언을 찾아낸다."""
    problems: list[str] = []
    blob = f"{headline}\n{body}"
    for wrong, right in BAD_ENDINGS:
        if wrong in blob:
            problems.append(f"어미 오류 '{wrong}' → '{right}'")
    found = NEWS_STYLE_RE.search(blob)
    if found:
        problems.append(f"기사체 전언 '{found.group(0)}' — 직접 겪은 말투가 아님")
    return problems


def normalize_headline(text: str) -> str:
    """제목 비교용 — 띄어쓰기·문장부호만 다른 같은 제목을 같은 것으로 본다."""
    return re.sub(r"[\s—–\-·.,!?'\"()\[\]]+", "", text or "")


def subject_problems(topic: ReviewTopic, headline: str, body: str) -> list[str]:
    """⑤ 팁 문장이 **이 주제** 이야기인가 — 다른 제도 이야기가 섞였으면 막는다.

    2026-12-13 pen-hr-1180538: 장기재직휴가 팁 본문에 "특히 배우자 출산휴가는 …" 이, 연가 팁
    본문에 "5일 장기재직휴가를 사용했더라" 가 섞여 있었다. 원문 블로그는 복무 지침 하나로 여러
    제도를 함께 이야기하기 때문이다. 제목·본문 어디에도 이 주제 낱말이 없는 글도 막는다.
    """
    problems: list[str] = []
    if not any(word in f"{headline}\n{body}" for word in _markers(topic)):
        problems.append(f"'{topic.label}' 낱말이 제목·본문에 없음 — 주제와 다른 글")
    for sentence in re.split(r"(?<=[.!?])\s+", body):
        other = off_topic(sentence.strip(), topic)
        if other:
            problems.append(f"'{topic.label}' 팁에 다른 제도 이야기('{other}')가 섞임")
            break
    return problems


def topic_problems(
    topic: ReviewTopic,
    *,
    source_title: str = "",
    source_text: str = "",
    program: dict[str, Any] | None = None,
) -> list[str]:
    """① 원문·공고가 주제와 같은 이야기인가 — 핵심 낱말 교집합이 하나도 없으면 막는다.

    확인할 수 있는 입력만 본다(source_text 가 없으면 공고만, 그것도 없으면 건너뜀).
    """
    problems: list[str] = []
    if source_title or source_text:
        if not topic_hits(topic, source_title, source_text):
            problems.append(
                f"주제와 무관한 원문 — '{topic.label}' 핵심 낱말({', '.join(topic.program_keywords)})이 원문에 없음"
            )
    if program and (program.get("attachment_text") or ""):
        blob = f"{program.get('name') or ''}\n{str(program.get('attachment_text') or '')[:PROGRAM_CHARS]}"
        if not any(word in blob for word in topic.program_keywords):
            problems.append(f"주제와 무관한 공고 — '{topic.label}' 핵심 낱말이 공고명·첨부에 없음")
        elif program.get("name") and not any(word in str(program.get("name")) for word in topic.program_keywords):
            # 첨부(복무 지침)에는 '연가'가 있어도 공고 제목이 다르면 다른 제도 공고다(2026-12-13)
            problems.append(
                f"주제와 무관한 공고 — '{topic.label}' 핵심 낱말이 공고 **제목**에 없음"
            )
    return problems


def reuse_problems(payload: dict[str, Any], existing: Iterable[dict[str, Any]] | None) -> list[str]:
    """② 같은 원문 재사용 금지·③ 제목 중복 금지 — 지금 DB 에 있는 행과 비교한다.

    existing 은 `source_key, headline, topic, program_id` 를 담은 행들(Supabase.review_index).
    같은 source_key 라도 같은 주제·같은 공고로 다시 쓰는 것은 갱신이라 막지 않는다.
    """
    problems: list[str] = []
    if not existing:
        return problems
    key = str(payload.get("source_key") or "")
    topic = str(payload.get("topic") or "")
    program = str(payload.get("program_id") or "")
    headline = normalize_headline(str(payload.get("headline") or ""))
    for row in existing:
        row_key = str(row.get("source_key") or "")
        if key and row_key == key:
            row_topic = str(row.get("topic") or "")
            row_program = str(row.get("program_id") or "")
            if (row_topic and topic and row_topic != topic) or row_program != program:
                problems.append(f"같은 원문을 다른 주제·공고에 재사용(source_key {key})")
            continue
        if headline and normalize_headline(str(row.get("headline") or "")) == headline:
            problems.append(f"제목이 이미 있음 — '{payload.get('headline')}'")
    return problems


def validate_tip(
    payload: dict[str, Any],
    *,
    source_text: str = "",
    program: dict[str, Any] | None = None,
    existing: Iterable[dict[str, Any]] | None = None,
    source_title: str = "",
) -> list[str]:
    """공개해도 되는 팁인가 — 문제 목록을 돌려준다(비어 있으면 통과).

    2026-12-04 품질 게이트: 원문·공고와 주제가 맞는가(①), 같은 원문 재사용(②),
    제목 중복(③), 어미 사전(④). 검사에 필요한 입력이 없으면 그 항만 건너뛴다.
    """
    problems: list[str] = []
    body = str(payload.get("body") or "").strip()
    headline = str(payload.get("headline") or "").strip()
    if not headline:
        problems.append("제목이 비어 있음")
    elif len(headline) > 60:
        problems.append(f"제목이 {len(headline)}자 (최대 60자)")
    if BLOG_TRACE_RE.search(headline):
        problems.append("제목에 블로그 흔적(블로그·요약·출처 등)")
    if len(body) < 60:
        problems.append(f"본문이 {len(body)}자 — 너무 짧음")
    if len(body) > 800:
        problems.append(f"본문이 {len(body)}자 (최대 800자)")
    if BLOG_TRACE_RE.search(body):
        problems.append("본문에 블로그 흔적(블로그·요약·출처·링크 등)")
    if "http" in body or "www." in body:
        problems.append("본문에 주소가 남음")
    if EMOJI_RE.search(body):
        problems.append("이모지가 남음")
    if not re.search(r"(저는|제가|나는|내가|저희|해요|더라|음\.|함\.|임\.)", body):
        problems.append("1인칭·말투 표시가 없음")
    if re.search(r"(습니다|입니다)[.!]\s*(습니다|입니다)", body):
        problems.append("공문체 문장이 이어짐")
    # 2026-12-26: "따라서 …" 로 시작하는 문장 — 원문을 이어 붙인 티가 난다
    problems.extend(conjunction_problems(body))
    # ④ 어미 사전 — 오탈자·기사체 전언
    problems.extend(ending_problems(headline, body))
    # ① 원문·공고 ↔ 주제
    topic = None
    try:
        topic = topic_of(str(payload.get("topic") or ""))
    except KeyError:
        topic = None
    if topic:
        problems.extend(
            topic_problems(
                topic,
                source_title=source_title or str(payload.get("source_title") or ""),
                source_text=source_text,
                program=program,
            )
        )
        # ⑤ 팁 문장이 이 주제 이야기인가 — 다른 제도 이야기가 섞였으면 막는다
        problems.extend(subject_problems(topic, headline, body))
    # ②③ 원문 재사용·제목 중복
    problems.extend(reuse_problems(payload, existing))
    if source_text:
        # 원문 문장을 그대로 옮기면 안 된다 — 20자 이상 같은 구간이 있으면 실패.
        # 문두 접속부사·양끝 구두점은 걷어 내고 비교한다 — "따라서 …"만 붙여 옮긴 문장도 잡히게(2026-12-26)
        for sentence in re.split(r"(?<=[.!?])\s+|\n", body):
            sentence = _strip_sentence_edges(sentence)
            if len(sentence) >= 20 and sentence in source_text:
                problems.append("원문 문장을 그대로 옮김")
                break
    return problems


def audit_rows(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """이미 게시된 팁을 같은 게이트로 다시 본다 — 새 게이트를 옛 행에 돌려 보는 자리다.

    원문 본문(source_text)은 DB 에 없다(내보내지 않는 값). 그래서 여기서는 제목(source_title)·
    공고명·어미·제목 중복만 본다 — 자동으로 다 내리지 않고 사람이 보고 고른다(CLI reviews-hide).
    """
    rows = [row for row in rows if isinstance(row, dict)]
    groups: dict[str, list[str]] = {}
    for row in rows:
        groups.setdefault(normalize_headline(str(row.get("headline") or "")), []).append(str(row.get("id") or ""))
    out: list[dict[str, Any]] = []
    for row in rows:
        problems = ending_problems(str(row.get("headline") or ""), str(row.get("body") or ""))
        problems.extend(conjunction_problems(str(row.get("body") or "")))
        key = normalize_headline(str(row.get("headline") or ""))
        others = [other for other in groups.get(key, []) if other and other != str(row.get("id") or "")]
        if others:
            problems.append(f"제목이 겹침 — 같은 제목 {len(others) + 1}건")
        try:
            topic = topic_of(str(row.get("topic") or ""))
        except KeyError:
            topic = None
        source_title = str(row.get("source_title") or "")
        if topic and source_title and not topic_hits(topic, source_title, ""):
            problems.append(f"원문 제목에 '{topic.label}' 핵심 낱말이 없음")
        if topic:
            # 2026-12-13: 이미 게시된 팁에도 다른 제도 이야기가 섞였는지 본다(사람이 보고 고른다)
            problems.extend(subject_problems(topic, str(row.get("headline") or ""), str(row.get("body") or "")))
        out.append({**row, "problems": problems})
    return out


def build_review(
    *,
    topic: ReviewTopic,
    item: dict[str, Any],
    text: str,
    tip: dict[str, Any],
    program: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """DB 에 넣을 후기 한 건 — 출처는 저장하되 화면(view)에는 내보내지 않는다."""
    return {
        "program_id": (program or {}).get("id"),
        "program_name": (program or {}).get("name"),
        "program_slug": (program or {}).get("slug"),
        "topic": topic.code,
        "kind": tip.get("kind") or "tip",
        "voice": tip.get("voice") or "해요체",
        "headline": tip.get("headline") or "",
        "body": tip.get("body") or "",
        "confidence": tip.get("confidence") or "rule",
        "source_key": source_key(item.get("link", "")),
        "source_site": site_name(item.get("link", "")),
        "source_title": item.get("title", ""),
        "source_url": mobile_url(item.get("link", "")),
        "source_date": str(item.get("postdate") or "")[:4] + ("-" + str(item.get("postdate"))[4:6] if len(str(item.get("postdate") or "")) >= 6 else ""),
        "source_chars": len(text),
    }


# ── 후보 모으기 ───────────────────────────────────────────────
def collect_topic(
    topic: ReviewTopic,
    *,
    per_query: int = 10,
    limit: int = 3,
    max_chars: int = 3500,
    today: dt.date | None = None,
    fetch=fetch_post,
    search=search_blog,
) -> dict[str, Any]:
    """주제 하나의 후보를 모은다 — 검색 → 글 열기 → 거르기. 각색은 rewrite_tip 이 맡는다."""
    today = today or dt.date.today()
    seen: set[str] = set()
    bloggers: set[str] = set()
    candidates: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    searched = 0
    for query in topic.queries:
        for item in search(query, display=per_query):
            key = mobile_url(item.get("link", ""))
            if not key or key in seen:
                continue
            seen.add(key)
            searched += 1
            pre = classify(item, "", today=today)
            if pre["excluded_reason"]:
                excluded.append({"title": item["title"], "url": key, "reason": pre["excluded_reason"]})
                continue
            if item.get("blogger") and item["blogger"] in bloggers:
                excluded.append({"title": item["title"], "url": key, "reason": "같은 작성자"})
                continue
            body = fetch(item["link"], max_chars=max_chars)
            if body.get("error"):
                excluded.append({"title": item["title"], "url": key, "reason": f"글을 열지 못함 ({body['error']})"})
                continue
            verdict = classify(item, body["text"], today=today, topic=topic)
            if verdict["excluded_reason"]:
                excluded.append({"title": item["title"], "url": key, "reason": verdict["excluded_reason"]})
                continue
            if item.get("blogger"):
                bloggers.add(item["blogger"])
            candidates.append({**item, "url": body["url"], "text": body["text"], "date": verdict["date"], "experience": verdict["experience"]})
            if len(candidates) >= limit * 2:
                break
        if len(candidates) >= limit * 2:
            break
    # 경험 신호가 있는 글 먼저, 그다음 최신 글
    candidates.sort(key=lambda c: c["date"], reverse=True)
    candidates.sort(key=lambda c: 0 if c["experience"] else 1)
    return {
        "topic": topic.code,
        "label": topic.label,
        "queries": list(topic.queries),
        "searched": searched,
        "candidates": candidates[:limit],
        "excluded": excluded[:20],
    }


def pick_program(topic: ReviewTopic, programs: Iterable[dict[str, Any]]) -> dict[str, Any] | None:
    """수집한 공고 중 이 주제와 가장 맞는 글 — **제목에** 주제 낱말이 있는 최신 글.

    제목 조건을 둔 이유(2026-12-13): 부산 `pen_hr` 장기재직휴가 지침 첨부에는 연가·육아휴직도 함께
    적혀 있다. 첨부 낱말만 보고 고르면 장기재직휴가 공고에 연가·배우자 출산휴가 팁이 달린다.
    """
    best: dict[str, Any] | None = None
    best_score = 0
    for program in programs:
        name = str(program.get("name") or "")
        blob = f"{name}\n{str(program.get('attachment_text') or '')[:PROGRAM_CHARS]}"
        hits = [word for word in topic.program_keywords if word in blob]
        if not hits or not any(word in name for word in hits):
            continue
        score = sum(2 if word in name else 1 for word in hits)
        if score > best_score:
            best, best_score = program, score
    return best if best_score >= 2 else None
