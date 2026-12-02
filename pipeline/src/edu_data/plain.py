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
    r"안내문?",
    r"공고문?",
    r"배포",
)
_TAIL_RE = re.compile(r"(?:\s*[,·]?\s*(?:" + "|".join(_TITLE_TAIL) + r"))+\s*$")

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
    """공고 제목에서 '송부·알림·에 관한 건' 꼬리표를 뗀다. 너무 짧아지면 원문을 쓴다."""
    raw = re.sub(r"\s{2,}", " ", str(title or "")).strip()
    if not raw:
        return ""
    previous = None
    value = raw
    while previous != value:
        previous = value
        value = _TAIL_RE.sub("", value).strip(" ,·-")
    if len(value) < 6:
        value = raw
    return value[:max_chars]


def plain_summary(lines: list[str], *, max_chars: int = 400) -> str:
    """요약 문장 목록 — 공문투를 걷어내고 한 문단으로."""
    cleaned = [plainify(line) for line in lines if str(line or "").strip()]
    return " ".join(part for part in cleaned if part)[:max_chars]
