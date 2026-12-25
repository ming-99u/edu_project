"""공문체 → 교직원 말투 (공고 제목·요약·핵심 값).

시·도교육청 지침은 공문 투로 쓴다. 그대로 화면에 올리면 교직원이 한 번 더 해석해야 한다.

    2026년 맞춤형복지제도 운영계획(안) 송부          → 2026년 맞춤형복지제도 운영계획
    1점은 1천원에 상당하는 것으로 봄                  → 1점 = 1천원
    ...하여 주시기 바랍니다                            → ...하세요
    금년 / 차년도 / 전년도                            → 올해 / 다음 연도 / 지난해
    귀 기관 / 귀교                                    → 소속 기관 / 우리 학교
    ~에 관한 건 / ~에 관한 사항                        → (꼬리표를 뗀다)

원칙: 뜻을 바꾸지 않는다. 확실한 꼬리표·상투어만 다듬고, 모르면 그대로 둔다.
이 파일은 import 가 없다(tests/test_plain.py 가 그대로 실행한다).
"""

from __future__ import annotations

import re

# 제목 꼬리표 — 끝에 붙어 뜻을 더하지 않는 것만
_TITLE_TAIL = (
    r"에\s*관한\s*(?:건|사항|지침|계획|안내|요청|통보|공고)",
    r"에\s*대한\s*(?:안내|지침|사항)",
    r"관련\s*(?:안내|공고|지침|사항)",
    r"\(안\)",
    r"\(시행용?\)",
    r"\(변경\s*안?\)",
    r"송부",
    r"알림",
    r"통보",
    r"요청",
    # "재공고"·"재안내"의 꼬리(공고·안내)는 자르지 않는다 — "…채용 재"로 잘렸다(2026-12-21)
    r"(?<!재)안내문?",
    r"(?<!재)공고문?",
    r"배포",
)
_TAIL_RE = re.compile(r"(?:\s*[,·]?\s*(?:" + "|".join(_TITLE_TAIL) + r"))+\s*$")

# 문장형 게시판 제목의 서술어 꼬리 — "…선발공고 재공고입니다." → "…선발공고 재공고" (2026-12-25)
# 부산학교인력채용(pen_job) 게시판 제목이 문장으로 끝나는 글이 목록 카드·API·llms.txt 에 그대로 나갔다
# (1187431·1187432). 꼬리 서술어만 떼고, 뜻을 더하는 말은 건드리지 않는다.
_SENTENCE_TAIL_RE = re.compile(r"\s*(?:입니다|습니다|합니다|됩니다)\s*[.。]?\s*$")

# 붙여 쓴 게시판 제목(띄어쓰기 없이 올라온 제목)의 최소 띄어쓰기 보정 (2026-12-25)
#   2027학년도부산예술중학교2차계약제교원선발공고(예술교과-미술)_재공고입니다.
#   → 2027학년도 부산예술중학교 2차 계약제교원 선발 공고(예술교과-미술) 재공고
# 띄어 쓴 제목은 건드리지 않는다 — "2027학년도부산…" 꼴(연도 뒤 붙음)이나 12자 넘게 이어진 낱말이 있을 때만 돈다.
_GLUED_TITLE = re.compile(r"\d{4}\s*학년도[가-힣]|[가-힣]{12,}")
_TITLE_SPACE_RULES = (
    # "2027학년도부산예술중학교" → "2027학년도 부산예술중학교" ("2026년도"는 건드리지 않는다)
    (re.compile(r"(\d{4}\s*(?:학년도|년도|년(?!도)))(?=[가-힣A-Za-z])"), r"\1 "),
    # "…부산예술중학교2차" → "…부산예술중학교 2차" (기관 이름 뒤에 붙은 숫자·낱말)
    (re.compile(r"([가-힣]{2,}(?:초등학교|중학교|고등학교|특수학교|유치원|교육지원청|교육청|도서관))(?=[가-힣\d])"), r"\1 "),
    # "2차계약제" → "2차 계약제" — 차시("1차시")는 건드리지 않는다
    (re.compile(r"(\d{1,2}\s*차)(?!시)(?=[가-힣])"), r"\1 "),
    # "자유학기제프로그램" → "자유학기제 프로그램", "프로그램개인위탁" → "프로그램 개인위탁"
    (re.compile(r"(자유학기제)(?=[가-힣])"), r"\1 "),
    (re.compile(r"(프로그램)(?=개인\s*위탁)"), r"\1 "),
    # "…선발공고"·"…채용재공고" → 낱말 경계에 공백
    # ("재공고"는 이미 나뉜 뒤 한 번 더 "재 공고"로 쪼개지지 않게 따로 둔다)
    (re.compile(r"([가-힣\)])((?:재공고)(?!문)|(?<!재)공고(?!문)|채용|선발|모집)"), r"\1 \2"),
    # "개인위탁운영자" → "개인위탁 운영자" ("개인 위탁"으로는 쪼개지 않는다)
    (re.compile(r"(개인\s*위탁)(?=운영자)"), r"\1 "),
    # 제목에 섞인 파일명 밑줄("(예술교과-미술)_재공고") — 공백으로
    (re.compile(r"(?<=[가-힣\d\)\]])_+(?=[가-힣\d\(])"), " "),
)


def _space_title(value: str) -> str:
    """붙여 쓴 제목에 최소한의 띄어쓰기를 넣는다 — 몇 번에 걸쳐야 낱말 경계가 다 나뉜다."""
    if not _GLUED_TITLE.search(value):
        return value
    for _ in range(4):
        before = value
        for pattern, replacement in _TITLE_SPACE_RULES:
            value = pattern.sub(replacement, value)
        value = re.sub(r"\s{2,}", " ", value).strip()
        if value == before:
            break
    return value

# 제목 뒤에 붙은 과목·직종 나열 대괄호 — `… 채용 공고[수학,지리,일반사회·윤리 …]` (2026-12-17)
# 공문 원문 제목이 70~98자가 되어 메타 제목·H1·채용 구조화 데이터에 그대로 나갔다.
# 열거형(구분자·긴 내용)만 걷어 낸다 — `[공고]`·`[붙임1]` 같은 짧은 꼬리표는 남긴다.
_BRACKET_ENUM = re.compile(r"\s*[\[【〔]\s*[^\[\]【】〔〕]{4,}?\s*[\]】〕]")


def _strip_bracket_enumerations(text: str) -> str:
    """제목 안의 열거형 대괄호 목록을 걷어 낸다 — 남는 제목이 너무 짧으면 plain_title 이 원문을 쓴다."""

    def repl(match: re.Match[str]) -> str:
        body = match.group(0).strip()[1:-1].strip()
        if re.search(r"[,，、·ㆍ/|]", body) or len(body) >= 16:
            return " "
        return match.group(0)

    return _BRACKET_ENUM.sub(repl, text)

_PHRASES = (
    # 숫자·단위
    (re.compile(r"(\d[\d,.]*\s*점)은\s*(\d[\d,.]*\s*(?:원|만원|천원))에?\s*상당하는\s*것으로\s*(?:봄|본다|합니다)"), r"\1 = \2"),
    (re.compile(r"1점\s*=\s*1,?000원"), "1점 = 1천원"),
    # 부탁·명령
    (re.compile(r"(?:하여|해)\s*주시기\s*바랍니다"), "해 주세요"),
    (re.compile(r"하시기\s*바랍니다"), "하세요"),
    (re.compile(r"(?:하기|하도록)\s*바랍니다"), "하세요"),
    (re.compile(r"하고자\s*하오니"), "하니"),
    (re.compile(r"하오니"), "하니"),
    (re.compile(r"(?:하여|해)\s*주시기\s*바람"), "해 주세요"),
    # 시점
    (re.compile(r"금년(?:도)?"), "올해"),
    (re.compile(r"차년도"), "다음 연도"),
    (re.compile(r"명년"), "내년"),
    (re.compile(r"전년도"), "지난해"),
    (re.compile(r"당해\s*(?:연도|년도)"), "올해"),
    (re.compile(r"익년(?:도)?"), "다음 해"),
    (re.compile(r"당월"), "이번 달"),
    (re.compile(r"차월"), "다음 달"),
    # 호칭
    (re.compile(r"귀\s*기관"), "소속 기관"),
    (re.compile(r"귀교"), "우리 학교"),
    (re.compile(r"각급\s*학교\(기관\)"), "각 학교·기관"),
    # 맺음말
    (re.compile(r"에\s*의한다?\.?$"), "에 따름"),
    (re.compile(r"에\s*따른다\.?$"), "에 따름"),
    (re.compile(r"와\s*같다\.?$"), "와 같음"),
    (re.compile(r"으로\s*한다\.?$"), "으로 함"),
    (re.compile(r"으로\s*정한다\.?$"), "으로 정함"),
    (re.compile(r"할\s*수\s*있도록\s*한다\.?$"), "할 수 있음"),
)

# 문장 사이 군더더기
_FILLER = (
    (re.compile(r"^\s*[-–—•·※☞]\s*"), ""),
    (re.compile(r"^\s*(?:예시|예)\s*[)．.]\s*"), ""),
    (re.compile(r"^\s*\d{1,2}[.)]\s+"), ""),
    (re.compile(r"\s*\(\s*\)\s*"), " "),
    (re.compile(r"\s*,\s*,\s*"), ", "),
    (re.compile(r"\s{2,}"), " "),
)


def plainify(text: str) -> str:
    """공문투 문장 하나를 교직원 말투로 — 뜻은 그대로, 상투어만 걷어낸다."""
    value = str(text or "").strip()
    if not value:
        return ""
    for pattern, replacement in _PHRASES:
        value = pattern.sub(replacement, value)
    for pattern, replacement in _FILLER:
        value = pattern.sub(replacement, value)
    return value.strip(" ,;·-")


def plain_title(title: str, *, max_chars: int = 120) -> str:
    """공고 제목에서 '송부·알림·에 관한 건' 꼬리표와 [과목 나열] 대괄호를 뗀다. 너무 짧아지면 원문을 쓴다."""
    raw = re.sub(r"\s{2,}", " ", str(title or "")).strip()
    if not raw:
        return ""
    previous = None
    value = re.sub(r"\s{2,}", " ", _strip_bracket_enumerations(raw)).strip()
    while previous != value:
        previous = value
        value = _SENTENCE_TAIL_RE.sub("", value).strip(" ,·-")
        value = _TAIL_RE.sub("", value).strip(" ,·-")
    value = _space_title(value)
    if len(value) < 6:
        value = raw
    return value[:max_chars]


def plain_summary(lines: list[str], *, max_chars: int = 400) -> str:
    """요약 문장 목록 — 공문투를 걷어내고 한 문단으로."""
    cleaned = [plainify(line) for line in lines if str(line or "").strip()]
    return " ".join(part for part in cleaned if part)[:max_chars]


# ── 첨부 본문 표시용 정리 (2026-12-05) ───────────────────────
# 첨부(한글·PDF)에서 뽑은 글자는 그대로 화면에 올리기 어렵다.
#   [★2026년 지침(누리집).pdf]      ← 파일명 머리
#   차 례
#   Ⅰ. 적용 대상 ··································· 1
#   - 3 -                            ← 쪽 번호
# 표·목차 조각이 한 문단 8,000자로 이어져 화면이 스크롤만 길어졌다.
# 그래서 표시에는 ① 파일명·목차·쪽번호를 걷어내고 ② 제목/불릿/문단으로 나눈 뒤
# ③ 1,200~1,500자에서 문장 경계로 끊는다. 원칙: 글자를 새로 만들지 않고, 보이는
# 모양만 다듬는다(원문 저장값 `attachment_text` 는 그대로 둔다 — 검색·재가공 근거).
_FILE_NAME = re.compile(
    r"^[\[\(<]?\s*[^\[\]\(\)<>]{0,120}\.(?:hwp|hwpx|hml|pdf|docx?|xlsx?|pptx?|zip|alz)\s*[\]\)>]?$",
    re.I,
)
_TOC_HEADING = re.compile(r"^[=\[\](<>\s]*(?:차\s*례|목\s*차)[=\[\]\)<>\s]*$")
# 문장 뒤에 붙은 목차 표제(`… 계획 (노사협력과) = 목 차 =`) — 그 앞까지는 본문, 뒤부터는 목차
_TOC_HEADING_INLINE = re.compile(r"(?:^|\s)[=\[]*\s*(?:차\s*례|목\s*차)\s*[=\]]*\s*")
# 목차 한 줄 — 점선으로 쪽번호를 잇는 줄(공문 목차의 표준 모양)
_TOC_LINE = re.compile(
    r"(?:[·ㆍ‧•]\s*){3,}|(?:[·ㆍ‧•]\s*){2,}\d{1,3}\s*$|\.{4,}\s*\d{1,3}\s*$|\.(?:\s*\.){4,}"
)
_TOC_TAIL_LEADER = re.compile(r"\s*(?:[·ㆍ‧•]\s*|\.\s*){3,}.*$")
_FILE_INLINE = re.compile(r"\[{1,2}.{0,160}?\.(?:hwpx|hwp|hml|pdf|docx?|xlsx?|pptx?|zip|alz)\]{1,2}", re.I)
_HANGUL = re.compile(r"[가-힣]")
_PAGE_MARK = re.compile(
    r"^(?:-\s*\d{1,4}\s*-|\d{1,4}\s*(?:/|of)\s*\d{1,4}|page\s*\d{1,4}(?:\s*(?:/|of)\s*\d{1,4})?)$",
    re.I,
)
_BARE_NUMBER = re.compile(r"^\d{1,3}$")
_ROMAN_ONLY = re.compile(r"^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]{1,4}[.)]?$")
# 제목 표시 — ㅁ·□·Ⅰ·1. 처럼 절을 여는 기호만. ❍·○·●·※ 는 불릿이라 제목으로 올리지 않는다
_HEADING_MARK = re.compile(
    r"^(?:[□■▣◈◇▤▥▦▧▨▩▶▷►❏❑ㅁ]|"
    r"[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]{1,4}[.)]?|\d{1,2}[.)]|[가-하][.)])\s*"
)
_BULLET_MARK = re.compile(r"^(?:[-–—•·∙‣❍○◦◎◇◆□■▸▶▷☞※✓✔]|[①-⑳])\s*")
# 문장이 끝난 모양 — 여기서만 문단을 끊는다(문장 중간에서 자르지 않는다)
_SENTENCE_END = re.compile(r"(?:다|요|함|음|됨|함\.|까|죠|네요|습니다|입니다|됩니다|하세요|바랍니다)\s*[.。!?]?$")
# 글 안에 문장이 하나라도 있는가 — PDF 표에서 뽑힌 "구분 항목 항목 값 값" 조각을 문단으로 올리지 않는다
_SENTENCE_ANY = re.compile(r"(?:다|요|함|음|됨|까|죠|습니다|입니다|됩니다|하세요|바랍니다)\s*[.。!?]?(?:\s|$)")
# 줄 앞에 붙은 파일명 머리 — `[(게시용) 2026년 … .hwpx] ㅁ 2026년 …`
_FILE_HEAD_INLINE = re.compile(
    r"^\[?\s*[^\[\]]{0,120}\.(?:hwp|hwpx|hml|pdf|docx?|xlsx?|pptx?|zip|alz)\s*\]?\s*", re.I
)
# 목차를 한 줄에 몰아 적은 머리줄 — 로마숫자 장 표시가 둘 이상
_TOC_INLINE = re.compile(r"(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]\s*\S+.*?){2,}")
_DATE_IN_LINE = re.compile(r"20\d{2}\s*[.\-/년]")


def _split_inline(text: str) -> list[str]:
    """한 줄로 붙은 덤프(문단 구분·줄바꿈이 사라진 글)를 절·불릿 표시에서 다시 나눈다.

    `paragraphs_html` 이 공백을 정리하면서 `\n` 이 사라져 8,000자가 한 줄에 들어 있는 글이 있다.
    """
    value = _FILE_HEAD_INLINE.sub(" ", text, count=1)
    value = re.sub(r"(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]\s*)?[^·ㆍ]{0,90}?(?:[·ㆍ]\s*){3,}\s*\d{1,3}", " ", value)
    value = re.sub(r"(?:^|\s)-\s*\d{1,4}\s*-\s*", "\n", value)
    value = re.sub(r"\s{2,}", " ", value).strip()
    value = re.sub(
        r"(?=\s(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]{1,3}\s|[❍○□■▶▷※☞]|\d{1,2}\.\s(?=[가-힣])|[-•]\s))",
        "\n",
        value,
    )
    return [line.strip() for line in value.split("\n") if line.strip()]


def _display_lines(text: str) -> list[str]:
    """표시용 한 줄 목록 — 파일명 머리·목차·쪽번호·표 조각을 걷어낸다."""
    out: list[str] = []
    in_toc = False
    raw_lines = [line for line in str(text or "").replace("\r", "").splitlines() if line.strip()]
    # 문단 구분이 사라진 한 줄 덤프는 절·불릿 표시에서 다시 나눈다
    if len(raw_lines) < 3:
        raw_lines = _split_inline(" ".join(raw_lines))
    for raw in raw_lines:
        line = re.sub(r"[ \t\u00a0]+", " ", raw).strip()
        if not line:
            in_toc = False
            continue
        if _FILE_NAME.match(line):
            continue
        # 문장 뒤에 붙은 첨부 파일명(`… 계획 [[붙임2]_… .hwpx]`)은 이름이 아니라 표식이다
        line = _FILE_INLINE.sub("", line).strip()
        if not line:
            continue
        # 한글이 없는 짧은 조각(`29.)`, `(2022)`)은 문장이 아니다
        if len(line) < 25 and not _HANGUL.search(line):
            continue
        if _FILE_HEAD_INLINE.match(line):
            line = _FILE_HEAD_INLINE.sub("", line, count=1).strip()
            if not line:
                continue
        if len(line) <= 120 and _TOC_INLINE.search(line):
            continue
        if _TOC_HEADING.match(line):
            in_toc = True
            continue
        toc_at = _TOC_HEADING_INLINE.search(line) if len(line) < 200 else None
        if toc_at and toc_at.start() > 0:
            in_toc = True
            line = line[: toc_at.start()].strip()
            if not line:
                continue
        # 목차 블록은 점선 줄에서만 이어진다 — 첫 실제 제목("Ⅰ. 적용 대상")에서 끝난다
        # 목차 블록은 점선 줄이거나 짧은 항목 이름이 이어진다 — 문장·긴 줄이 나오면 끝난다
        if in_toc and not _TOC_LINE.search(line) and not re.search(r"\s\d{1,3}\s*$", line):
            if (
                _HEADING_MARK.match(line)
                or _BULLET_MARK.match(line)
                or len(line) > 30
                or ":" in line
                or "：" in line
                or _SENTENCE_END.search(line)
            ):
                in_toc = False
        if _TOC_LINE.search(line):
            continue
        # 문장 뒤에 붙은 목차 점선(`제2장 노동조합 활동 · · · · ·`)은 꼬리만 뗀다
        if _TOC_TAIL_LEADER.search(line):
            line = _TOC_TAIL_LEADER.sub("", line).strip()
            if not line:
                continue
        if _PAGE_MARK.match(line) or _BARE_NUMBER.match(line) or _ROMAN_ONLY.match(line):
            continue
        if in_toc:
            continue
        # 표 행(값 | 값)은 문장이 아니라 조각이다 — 두 칸이면 "라벨: 값"으로, 아니면 버린다
        if "|" in line:
            cells = [cell.strip() for cell in line.split("|") if cell.strip()]
            if len(cells) == 2 and cells[0] not in ("구분", "항목", "내용", "비고", "연번", "번호"):
                line = f"{cells[0]}: {cells[1]}"
            else:
                continue
        # 같은 줄이 쪽마다 되풀이되는 머리글·바닥글은 한 번만
        if out and out[-1] == line:
            continue
        out.append(line)
    return out


def _split_long(paragraph: str, *, paragraph_chars: int) -> list[str]:
    """긴 문단을 문장 경계에서 나눈다 — 한 문단이 화면 폭을 넘어 한 덩어리로 보이지 않게."""
    parts: list[str] = []
    rest = paragraph.strip()
    while len(rest) > paragraph_chars:
        cut = -1
        for match in re.finditer(r"(?<=[.。!?])\s+", rest[: paragraph_chars + 40]):
            cut = match.start()
        if cut < paragraph_chars // 2:
            cut = rest.rfind(" ", 0, paragraph_chars)
        if cut < paragraph_chars // 2:
            cut = paragraph_chars
        parts.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    if rest:
        parts.append(rest)
    return [part for part in parts if part]


def display_blocks(
    text: str, *, limit: int = 1500, paragraph_chars: int = 460
) -> list[tuple[str, str]]:
    """첨부 본문 → 표시용 블록 목록 `[(kind, text)]` (kind: heading·bullet·para).

    글자를 새로 만들지 않는다. 파일명·목차·쪽번호만 걷어내고, 제목/불릿/문단으로 나눈 뒤
    `limit` 자에서 문장 경계로 끊는다. 화면(pipeline.body_html)과 요약(refine)이 함께 쓴다.
    """
    blocks: list[tuple[str, str]] = []
    buffer: list[str] = []
    total = 0

    def flush() -> None:
        nonlocal buffer, total
        if not buffer:
            return
        paragraph = " ".join(buffer).strip()
        buffer = []
        if paragraph:
            for part in _split_long(paragraph, paragraph_chars=paragraph_chars):
                blocks.append(("para", part))
                total += len(part)

    for index, line in enumerate(_display_lines(text)):
        heading = _HEADING_MARK.match(line)
        bullet = _BULLET_MARK.match(line)
        body = re.sub(r"^[\s:：·.\-–—]+|^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]{1,4}[.)]?\s*", "", _HEADING_MARK.sub("", line)).strip(" -–—·")
        if not body:
            continue
        # 표지·머리말 조각(짧고 문장이 아닌 줄)은 첫 제목 전까지만 버린다
        before_start = not blocks and not buffer
        if before_start and not heading and not bullet and len(line) < 20 and not _SENTENCE_END.search(line):
            continue
        if (
            heading
            and len(body) <= 45
            and not _SENTENCE_END.search(body)
            and not body.endswith(":")
            and not _DATE_IN_LINE.search(body)
            and "~" not in body
        ):
            flush()
            blocks.append(("heading", body))
            total += len(body)
            continue
        if bullet or _BULLET_MARK.match(line):
            flush()
            item = _BULLET_MARK.sub("", line).strip()
            # 숫자만 늘어선 표 행(`- - 600 400 -`)은 불릿이 아니다
            if len(item) >= 8 and (re.search(r"[가-힣]", item) or len(item.split()) <= 3):
                blocks.append(("bullet", item))
                total += len(item)
            continue
        if heading:
            # 제목처럼 보이지만 문장이 끝난 줄 — 문단으로 이어 붙인다
            line = body
        buffer.append(line)
        if len(" ".join(buffer)) >= paragraph_chars:
            flush()
        if total >= limit:
            break

    flush()
    # 쪽마다 되풀이되는 머리글("Ⅰ 단체보험구성" 등)은 한 번만 — 두 번째부터는 같은 말의 반복이다
    seen_headings: dict[str, int] = {}
    cleaned: list[tuple[str, str]] = []
    for kind, body in blocks:
        if kind == "heading":
            seen_headings[body] = seen_headings.get(body, 0) + 1
            if seen_headings[body] > 1:
                continue
        # 문장이 없는 문단은 표 조각이다(화면에서는 읽을 수 없는 낱말 나열)
        if kind == "para" and len(body) < 400 and not _SENTENCE_ANY.search(body):
            continue
        cleaned.append((kind, body))
    blocks = cleaned
    # 상한에서 자른다 — 마지막 블록은 문장 경계에서
    out: list[tuple[str, str]] = []
    used = 0
    for kind, body in blocks:
        if used + len(body) > limit:
            remain = limit - used
            if remain >= 80:
                cut = body.rfind(" ", 0, remain)
                out.append((kind, body[: cut if cut > 0 else remain].rstrip(" ,·-") + " …"))
            break
        out.append((kind, body))
        used += len(body)
    return out


def display_text(text: str, *, limit: int = 1500, paragraph_chars: int = 460) -> str:
    """첨부 본문 → 화면에 올릴 글(문단 사이 빈 줄). 파일명·목차·쪽번호를 걷어내고 문장 경계에서 끊는다."""
    blocks = display_blocks(text, limit=limit, paragraph_chars=paragraph_chars)
    return "\n\n".join(body for _, body in blocks).strip()
