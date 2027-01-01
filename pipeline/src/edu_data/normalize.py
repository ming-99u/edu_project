"""1차 가공 — HTML 정리, 날짜 파싱, 분류(카테고리) 판정, 모집 상태.

교육청 게시판 글은 "지원사업 공고"가 아니라 **지침·운영계획 안내문**이 대부분이라
기간이 없고 대상도 글마다 다르다. 그래서 여기서는 확실한 것만 만든다:

* 제목·본문 → 카테고리(6종) — 키워드 점수, 동점이면 소스 기본 분류
* 등록일 → posted_at, 본문의 "신청기간/청구기간 ... ~ ..." → apply_start/apply_end
* 마감 문구("...까지") → deadline (YYYY-MM-DD)
"""

from __future__ import annotations

import datetime as dt
import html
import re
from typing import Any, Iterable

CATEGORIES = ("맞춤형복지", "복무·휴가", "수당·급여", "연수·자격", "기간제·공무직", "제휴·생활")

# 카테고리별 키워드 — (단어, 가중치). 제목에 있으면 ×3, 본문에 있으면 ×1.
CATEGORY_KEYWORDS: dict[str, tuple[tuple[str, int], ...]] = {
    "맞춤형복지": (
        ("맞춤형복지", 5), ("맞춤형 복지", 5), ("복지점수", 4), ("복지포인트", 4), ("선택적복지", 3),
        ("단체보험", 3), ("단체실손", 3), ("건강검진", 2), ("휴양", 2), ("복지제도", 3),
        ("후생복지", 3), ("복지항목", 3), ("복지비", 2),
    ),
    "복무·휴가": (
        ("복무", 4), ("연가", 4), ("병가", 4), ("휴직", 3), ("육아휴직", 4), ("공가", 4),
        ("특별휴가", 4), ("가족돌봄", 3), ("출산휴가", 3), ("배우자출산", 3), ("근무시간", 3),
        ("당직", 2), ("초과근무", 2), ("연차", 3), ("휴가", 3), ("정근", 1),
    ),
    "수당·급여": (
        ("수당", 4), ("급여", 4), ("호봉", 4), ("보수", 3), ("연금", 3), ("성과상여", 4),
        ("임금", 2), ("정근수당", 4), ("명절휴가비", 3), ("연말정산", 3), ("4대보험", 2),
        ("소득세", 2), ("원천징수", 2),
    ),
    "연수·자격": (
        ("연수", 4), ("자격", 3), ("연구년", 4), ("학자금", 4), ("교육훈련", 3), ("파견", 2),
        ("승진", 3), ("자율연수", 4), ("직무연수", 4), ("대학원", 3), ("장학", 2), ("학점", 2),
    ),
    "기간제·공무직": (
        ("기간제교원", 5), ("기간제 교원", 5), ("기간제교사", 5), ("기간제 교사", 5), ("기간제", 4),
        ("교육공무직", 5), ("공무직", 4), ("무기계약", 3),
        ("계약제교원", 4), ("노무", 3), ("단체협약", 3), ("임금협약", 3), ("근로계약", 3),
        ("정규직 전환", 4), ("대체교원", 4), ("강사", 1),
        # 2026-12-09: 채용 공고가 "전문상담"(상담 2×3=6)·"자격" 같은 낱말에 밀려
        # 제휴·생활(금성고 기간제교사)·연수·자격(북부교육청 시설관리실무사)으로 갔다.
        # 채용·직종 낱말을 기간제·공무직 쪽에 세게 준다 — 이 허브가 채용 글의 자리다.
        ("시간강사", 4), ("채용", 3), ("실무사", 3),
    ),
    "제휴·생활": (
        ("공제회", 4), ("사학연금", 4), ("제휴", 4), ("할인", 3), ("금융", 2), ("숙박", 3),
        ("카드", 2), ("대출", 3), ("보험료", 2), ("마음건강", 3), ("심리상담", 3), ("상담", 2),
        ("병원", 2), ("의료", 2), ("여행", 2), ("리조트", 3),
    ),
}

# 같은 점수일 때 더 '구체적인 대상'을 먼저 고른다 (예: "교육공무직원 맞춤형복지" → 기간제·공무직)
PRIORITY = ("기간제·공무직", "맞춤형복지", "복무·휴가", "수당·급여", "연수·자격", "제휴·생활")

_WS = re.compile(r"[\s\u00a0]+")
# Postgres text 가 저장할 수 없는 제어문자 — 줄바꿈(\n)·탭(\t)만 남긴다
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TAGS = re.compile(r"<[^>]+>")
_DATE = re.compile(r"(20\d{2})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})")
# 날짜 한 조각 — 2026.12.8. / 2026년 12월 4일 / 2026-12-08. 끝의 `일`까지 받는다
_DATE_PART = r"(20\d{2})[.\-/년]\s*(\d{1,2})[.\-/월]\s*(\d{1,2})\.?\s*일?"
# 요일 괄호(화)·(금)와 시각(13:00·15시)
_WEEKDAY = r"(?:\([^)]{0,12}\))?"
_TIME = r"(?:\d{1,2}\s*[:시]\s*\d{0,2}\s*분?)?"
# 기간 라벨 — "신청기간"·"원서 접수 기간 -"·"채용공고:"·"가. 기간 :"
#   2026-12-09: 부산 학교인력채용 공고는 라벨을 이렇게 적는다.
#     "1. 원서 접수 기간 - 2026.12.8.(화) ~ 2026.12.11.(금) 13시"  (라벨과 날짜 사이에 `-`)
#     "3. 채용공고: 2026. 12. 4.(금) ~ 12.10.(목) 16:00까지"      (접수·신청이 아니라 채용공고)
#     "가. 기간 : 2026. 12. 1. ~ 12. 15."                          (가항 표식 + 기간만)
#   예전 패턴은 라벨 바로 뒤에 날짜가 와야 해서 이 세 꼴을 모두 놓쳤고, 금성고 기간제교사 글이
#   "상시 신청 가능"으로 남아 /open·D-day·JobPosting 에서 빠졌다.
_PERIOD_LABEL = (
    r"(?:(?:[가-하]\.|[①-⑳]|\d{1,2}\.)\s*)?"  # 목록 표식 "가." "1." "①"
    r"(?:(?:원서\s*)?(?:신청|접수|청구|제출|응모|공모|모집|운영|적용)\s*(?:공고|기간|일정)?"
    r"|채용\s*공고"
    # "기간"만 적은 줄 — "사업기간"·"채용기간" 같은 다른 낱말의 꼬리는 잡지 않는다
    r"|(?<![가-힣])기간)"
)
# 시작 날짜의 해는 없을 수 있다 — 표 행 "접수기간 | 12. 9.(수) ~ 12. 15.(화) 17:00" 처럼
# 문서 안에 한 번만 해를 적고 표에서는 생략한다. 해는 parse_period 가 게시일·앞선 날짜에서 물려받는다
# (2026-12-10: 유아놀이상담사 모집 글이 이 꼴이라 기간을 못 읽어 '상시'로 남았다).
# 기간 구간의 물결표 — 반각 `~`·`∼`(U+223C)·`-`·`–` 에 더해 **전각 `～`(U+FF5E)·`〜`(U+301C)** 도 받는다.
#   2026-12-12 점검: 부산 학교인력채용 "기간: 2026.12.11.(금) 16:00 ～ 2026.12.16.(수) 10:00"(한글 입력기에서
#   찍히는 전각 물결표)을 못 읽어 `pen-job-1186245` 가 `/open`·D-day·JobPosting 에서 '기간 확인'으로 빠졌다.
#   같은 날 다른 채용 글은 반각 `~` 라 정상으로 보였다.
_RANGE_SEP = r"[~∼\-–～〜]"
_PERIOD = re.compile(
    _PERIOD_LABEL
    + r"\s*[:：\-–|]?\s*"  # 라벨과 날짜 사이의 `:` `-`, 표 칸 구분자(`접수기간 | 12. 9. ~ 12. 15.`)
    + r"(?:(20\d{2})[.\-/년]\s*)?(\d{1,2})[.\-/월]\s*(\d{1,2})\.?\s*일?"
    + rf"\s*{_WEEKDAY}\s*{_TIME}\s*{_RANGE_SEP}\s*"
    + r"(?:(20\d{2})[.\-/년]\s*)?(\d{1,2})[.\-/월]\s*(\d{1,2})"
)
# 정정(변경) 공고 — 한 문서에 '변경 전'과 '변경 후'가 함께 적히면 지금 기준은 '변경 후'다.
#   2026-12-10 부산알로이시오초 사무직원 정정 공고: 본문이
#   "1.변경 전 가. 응시원서 접수 : 2026.12.21.(월)~ 12.22.(화) 16:00 … 2.변경 후 가.응시원서접수 : … 12.23.(수) 16:00"
#   이라 첫 구간(변경 전)을 잡아 마감을 하루 이르게(12-22) 만들었다. 헤드라인·배지·JSON-LD 가 모두 틀렸다.
_AMEND_AFTER = re.compile(r"(?:변경|정정|수정)\s*후(?![가-힣])")
# 기간 라벨의 뜻 — 같은 문서에 '계약 기간'과 '접수기간'이 함께 있으면 신청 기간은 앞이 아니라 뒤다.
#   2026-12-10 유아놀이상담사 공고: "가. 계약 기간: 2027. 1. 1. ~ 2027. 12. 31." 이 먼저 나와,
#   첫 구간을 그대로 집으면 접수(12. 9.~12. 15.) 대신 계약 기간이 신청 기간이 된다.
_PERIOD_HINTS = (("접수", 2), ("신청", 2), ("원서", 1), ("모집", 1), ("응모", 1), ("공모", 1), ("청구", 1))
_PERIOD_NOT = ("계약", "사업", "채용", "근로", "활동", "보장", "임용", "근무")
# 신청을 가리키는 라벨 — 이 중 하나가 붙은 구간이 하나라도 있으면 그것이 신청 기간이다 (2026-12-15).
#   2026-12-15 pen_job:1186413(부산삼육초 과학실무원): "가. 계약(근무)기간: 2027. 3. 2. ~ 12. 30." 이 먼저 나오고
#   "나. 접수기간: 2026. 12. 14. ~ 12. 18." 이 뒤에 있어, 점수 차(-3 vs +2)로도 갈렸어야 하는데 라벨을 14자 창으로
#   잘라 보는 탓에 앞 줄 '계약'이 뒤 줄 라벨을 덮었다. 라벨은 **같은 줄**에서 읽고, 신청 라벨이 있으면 그것을 먼저 본다.
_APPLY_LABEL = ("접수", "신청", "원서", "모집", "응모", "공모", "청구")
_LABEL_WORDS = _APPLY_LABEL + _PERIOD_NOT + ("기간", "공고", "일정", "제출")
_DEADLINE = re.compile(
    _DATE_PART
    + rf"\s*{_WEEKDAY}\s*{_TIME}\s*시?\s*(?:까지|마감)"
    + r"|(?:마감|마감일|청구\s*마감)\s*[:：]?\s*"
    + _DATE_PART
)
# 구간이 끝나며 "…까지"로 닫는 꼴 — "채용공고: 2026. 12. 4.(금) ~ 12.10.(목) 16:00까지".
# 끝 날짜에 해가 없으면(12.10.) _DEADLINE 이 잡지 못한다. 구간의 끝을 마감으로 본다.
_UNTIL_AFTER_PERIOD = re.compile(
    r"^[.일]?\s*(?:\([^)]{0,12}\)|\d{1,2}\s*[:시]\s*\d{0,2}\s*분?|\s)*시?\s*(?:까지|마감)"
)
# 한쪽 날짜 + "까지" — "원서는 12월 11일 13시까지", "12월 11일(금) 18:00까지" (2026-12-27 pen_job:1185851).
# 기간 구간(~)이 없어 _PERIOD 가 못 읽는 꼴 — 해는 게시일·문서의 해를 물려받는다.
_SINGLE_UNTIL = re.compile(
    r"(?:(20\d{2})년\s*)?(\d{1,2})월\s*(\d{1,2})일\s*"
    + rf"{_WEEKDAY}\s*{_TIME}\s*시?\s*(?:까지|마감)"
)


def strip_control(value: object) -> str:
    """제어문자(\x00 등)를 지운 문자열 — Postgres text 가 받지 못하는 글자를 만든다.

    HWP·PDF 첨부에서 \x00 이 섞여 오면 `edu_upsert_program` 이 HTTP 400
    (`22P05 unsupported Unicode escape sequence — \\u0000 cannot be converted to text`)으로
    실패하고 그 글만 조용히 빠진다(2026-12-02 jbe_budget:1030923 실측).
    """
    if value is None:
        return ""
    return _CONTROL.sub("", str(value))


def deep_strip(value: Any) -> Any:
    """dict·list 안까지 제어문자를 지운다 — DB payload 경계용(구조와 숫자는 그대로)."""
    if isinstance(value, str):
        return _CONTROL.sub("", value)
    if isinstance(value, dict):
        return {key: deep_strip(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [deep_strip(item) for item in value]
    return value


def clean(value: object) -> str:
    if value is None:
        return ""
    return _WS.sub(" ", strip_control(value)).strip()


# 신청방법으로 쓸 수 없는 조각 — 조사로 시작하는 문장 꼬리.
#   2027-01-01 pen_welfare:1162036: 게시글 본문 "청구 방법**을** 붙임과 같이 안내드리니…" 에서
#   라벨 `청구 방법` 뒤를 그대로 잘라 "을 붙임과 같이 안내드리니, 보험 청구 시 활용하시기 바랍니다." 가
#   apply_method 로 저장돼 /api/programs·에이전트에 그대로 나갔다.
_APPLY_FRAGMENT_HEAD = re.compile(
    r"^(?:을|를|에|의|은|는|이|가|와|과|도|만|으로|로|에서|에게|부터|까지|및)(?:\s|$|[,，])"
    r"|^(?:하시|주시|하여|하도록|바랍니다|바라며|안내드리니)"
)


def sane_apply_method(value: object) -> str:
    """신청방법 칸에 쓸 수 있는 문구인지 — 조사로 시작하는 문장 꼬리 조각이면 빈 문자열."""
    text = clean(value)
    if not text or len(text) > 120:
        return ""
    if _APPLY_FRAGMENT_HEAD.match(text):
        return ""
    return text


# 제목에 솜인 파일명 표시(밑줄) — "공무원결원대체(시설관리쉤무사_기간제) 채용"
# 2026-12-11: 부산 학교인력채용 제목에 첨부 파일명이 붙어, H1·목록·RSS 에 밑줄이 그대로 나갔다.
# 밑줄 앞뒤 중 한쪽이라도 한글이면 파일명 혼적이다 — `a_b` 같은 영문 코드는 건드리지 않는다.
_TITLE_UNDERSCORE = re.compile(r"(?<=[가-힣])\s*_\s*|\s*_\s*(?=[가-힣])")


def tidy_title(value: object) -> str:
    """게시판 제목에서 파일명 밑줄·중복 공백을 걸러 낸다."""
    return _WS.sub(" ", _TITLE_UNDERSCORE.sub(" ", strip_control(value))).strip()


# "상시 접수", "매월 1~15일 신청" 처럼 날짜가 없는 상시·정기 접수 문구 — 마감일 대신 이 문장을 싣는다.
# 2026-12-11: 전북 공무원 주택임차비(상시 접수·매월 1~15일 신청)처럼 날짜가 없으면 deadline 이 비어
# /open 이 '기간 확인'으로 밀어냈다(어제 수정 부작용으로 상시 0건).
_ALWAYS_PERIOD = re.compile(
    r"(?:상시|수시|연중|매월|매달|매년|분기|반기|정기)\s*(?:접수|신청|모집|지원|운영|채용)"
    r"|연중\s*수시"
    r"|매월\s*\d{1,2}\s*일"
)
_ALWAYS_STOP = re.compile(r"[.。\n]|\s+[·ㆍ/]\s+|\s{2,}")


def always_period_phrase(value: object, *, max_chars: int = 60) -> str:
    """날짜 없이 적힌 상시·정기 접수 문구를 그대로 꺼낸다 — 없으면 빈 문자열.

    "상시 접수·지원 · 지원기간 2년" -> "상시 접수·지원"처럼 첫 토막만 남긴다.
    잃어버리지 않게 원문 문장을 쓰고, 문장 경계(마침표·줄바꿈)에서 끊는다.
    """
    text = clean(value)
    if not text:
        return ""
    match = _ALWAYS_PERIOD.search(text)
    if not match:
        return ""
    tail = text[match.start() :]
    stop = _ALWAYS_STOP.search(tail)
    phrase = (tail[: stop.start()] if stop else tail).strip(" ,·ㆍ/-")
    return phrase[:max_chars].strip()



def strip_tags(value: object) -> str:
    if value is None:
        return ""
    text = re.sub(r"(?i)<br\s*/?>", "\n", str(value))
    text = re.sub(r"(?i)</(p|li|tr|div|h[1-6])\s*>", "\n", text)
    text = _TAGS.sub("", text)
    text = html.unescape(text).replace("\u00a0", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(line for line in lines if line)).strip()


def html_to_text(value: object, *, limit: int | None = None) -> str:
    out = strip_tags(value)
    if limit and len(out) > limit:
        out = out[: limit - 1].rstrip() + "…"
    return out


def ymd(value: object) -> str | None:
    """'2026.03.31.' / '2026-11-30' / '2026년 3월 5일' → 'YYYY-MM-DD'."""
    if not value:
        return None
    match = _DATE.search(str(value))
    if not match:
        return None
    year, month, day = (int(part) for part in match.groups())
    try:
        return dt.date(year, month, day).isoformat()
    except ValueError:
        return None


def all_dates(value: object) -> list[str]:
    if not value:
        return []
    out: list[str] = []
    for match in _DATE.finditer(str(value)):
        try:
            out.append(dt.date(*(int(p) for p in match.groups())).isoformat())
        except ValueError:
            continue
    return out


def _current_section(body: str) -> tuple[str, bool]:
    """정정 공고면 '변경 후'부터의 본문과 그렇다는 표시 — 아니면 (본문, False).

    '변경 후' 뒤가 너무 짧으면(제목만 있고 내용이 없는 경우) 원문 전체를 그대로 본다.
    """
    match = _AMEND_AFTER.search(body)
    if not match:
        return body, False
    tail = body[match.end():]
    if len(tail.strip()) < 20:
        return body, False
    return tail, True


def _inherit_year(body: str, position: int, default_year: object = None) -> str:
    """해가 빠진 날짜에 물려줄 연도 — 게시일(있으면) 먼저, 없으면 문서 첫 날짜의 해.

    표 행 `12. 9. ~ 12. 15.` 는 해가 없어도 문서 머리에 적힌 날짜와 같은 해다.
    뒤에 나오는 '계약 기간(2027. 1. 1.)'을 물려주면 안 되므로, 기간에 가장 가까운 날짜가 아니라
    문서에서 처음 나오는 날짜(공고일·게시일 자리)의 해를 쓴다.
    해를 못 찾으면 빈 문자열을 돌려주고, 부르는 쪽이 날짜를 만들지 않는다(추정해서 엉뚱한 해로 만들지 않는다).
    """
    if default_year:
        year = str(default_year)[:4]
        if re.fullmatch(r"20\d{2}", year):
            return year
    first = _DATE.search(body)
    if first:
        return first.group(1)
    before = list(re.finditer(r"(20\d{2})", body[:position]))
    if before:
        return before[-1].group(1)
    after = re.search(r"(20\d{2})", body[position:])
    return after.group(1) if after else ""


def _period_label(body: str, match: re.Match[str]) -> str:
    """매치에 붙은 라벨 — 같은 줄의 앞 토막과 매치 첫머리를 함께 본다("접수기간"/"계약 기간")."""
    line_start = body.rfind("\n", 0, match.start())
    same_line = body[(line_start + 1 if line_start >= 0 else 0): match.start() + 12]
    if any(word in same_line for word in _LABEL_WORDS):
        return same_line
    # 라벨이 윗줄에 따로 있는 표(라벨 줄 + 날짜 줄)는 앞 토막을 넓게 본다
    return body[max(0, match.start() - 14): match.start() + 12]


# 라벨 창을 자를 경계 — 문장 끝(.)·표 칸(|)·목록 표식("가." "3.") 뒤부터가 이 항목의 라벨이다.
#   clean() 이 줄바꿈을 공백으로 합치므로 정규식으로 경계를 찾는다.
_LABEL_BOUNDARY = re.compile(r"(?:[.。|]\s+)|(?:(?<!\d)\d{1,2}\.\s+)|(?:\s[가-하]\.\s+)")


def _label_window(body: str, match: re.Match[str], *, back: int = 36) -> str:
    """매치 바로 앞 항목의 라벨 토막 + 매치 첫머리 — 표 머리글까지 닿도록 넓게 본다.

    2026-12-23 pen_job:1187161 — 게시판 본문이 "3. 채용 기간 : 2027.3.1.~2028.2.29." 뿐이라
    그 구간이 신청 기간으로 잡혔다. 항목 경계부터만 라벨로 읽어 "채용"을 찾아낸다.
    첨부 표에서 라벨과 날짜가 떨어진 "5 | | 응시원서 접수 가. 기간: 2026년 12월 21일 ~ 12월 28일"
    은 경계 뒤 "응시원서 접수 가. 기간:" 전체가 라벨이 된다.
    """
    start = max(0, match.start() - back)
    prefix = body[start: match.start()]
    cuts = list(_LABEL_BOUNDARY.finditer(prefix))
    if cuts:
        prefix = prefix[cuts[-1].end():]
    return prefix + body[match.start(): match.start() + 12]


def _is_term_label(label: str) -> bool:
    """계약·근무·채용 같은 '이용 기간' 라벨 — 신청 기간이 아니다.

    "채용공고: 2026. 12. 4. ~ 12. 10."(공고문에 적힌 접수 구간)은 예외로 둔다.
    """
    if any(word in label for word in _APPLY_LABEL):
        return False
    if "공고" in label:
        return False
    return any(word in label for word in _PERIOD_NOT)


def _best_period(body: str) -> re.Match[str] | None:
    """본문의 기간 표기 중 '신청 기간'다운 것 — 라벨 낱말로 점수를 매기고, 같으면 앞에 있는 것.

    신청 라벨(접수·원서·모집…)이 붙은 구간이 하나라도 있으면, 계약·임용·근무 라벨 구간은 고르지 않는다 (2026-12-15).
    """
    best: re.Match[str] | None = None
    best_score = -99
    best_apply = False
    for match in _PERIOD.finditer(body):
        label = _period_label(body, match)
        # 2026-12-23 pen_job:1187161 — 본문에 신청 구간이 없고 "채용 기간: 2027.3.1.~2028.2.29."
        # 만 있으면 그것이 계약기간인데도 신청 기간으로 골라버렸다(apply_end=2028-02-29).
        # 계약·근무·채용 라벨 구간은 신청 라벨이 없으면 아예 후보에서 뺀다 — 그러면 첨부의
        # '응시원서 접수' 구간을 읽는 parse_application_period 로 넘어간다.
        if _is_term_label(_label_window(body, match)):
            continue
        score = sum(weight for word, weight in _PERIOD_HINTS if word in label)
        if any(word in label for word in _PERIOD_NOT):
            score -= 3
        is_apply = any(word in label for word in _APPLY_LABEL)
        if is_apply and not best_apply:
            best, best_score, best_apply = match, score, True
        elif is_apply == best_apply and score > best_score:
            best, best_score = match, score
    return best


# ── 공고문 연도 오기 보정 (2026-12-19) ─────────────────────
#
# 2026-12-19 점검: 장평중 `pen-job-1186897` 공고문이 "2027년 12월 18일∼ 12월 22일" 처럼
# 공고 연도를 1년 뒤로 잘못 적어, 오늘 공고의 마감일이 2027-12-22(D-368)로 저장됐다.
# 같은 문서의 시험 일정은 "2027년 12월 23(수)"·"2027년 12월 24일(목)" 인데,
# 요일은 2026년 12월 23일(수)·24일(목)과 맞는다 — 원문의 요일 표기를 대조해 연도를 1년 앞당긴다.
_WEEKDAY_CHARS = "월화수목금토일"
_DATED_WEEKDAY = re.compile(
    r"(20\d{2})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*\.?\s*일?\s*"
    r"(?:\(\s*([월화수목금토일])\s*\)|([월화수목금토일])\s*요일)"
)


def _as_date(value: object) -> dt.date | None:
    """게시일 문자열('2026-12-18'·'2026.12.18') → date. 해만 있어도 받는다."""
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if not value:
        return None
    m = re.search(r"(20\d{2})\s*[.\-/년]?\s*(\d{1,2})?\s*[.\-/월]?\s*(\d{1,2})?", str(value))
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2) or 1), int(m.group(3) or 1))
    except ValueError:
        return None


def _shift_year(date: dt.date, delta: int) -> dt.date | None:
    try:
        return date.replace(year=date.year + delta)
    except ValueError:  # 2월 29일
        return None


def _weekday_char(date: dt.date) -> str:
    return _WEEKDAY_CHARS[date.weekday()]


def _year_is_future(date: dt.date, posted: dt.date | None) -> bool:
    """게시일보다 1년 이상 뒤 날짜 — 신청 기간으로는 연도 오기 후보다."""
    if posted is None:
        return False
    if date.year >= posted.year + 2:
        return True
    return date.year == posted.year + 1 and (date.month, date.day) >= (posted.month, posted.day)


def _dated_weekdays(body: str) -> list[tuple[dt.date, str]]:
    """본문에서 '날짜 + 요일' 표기를 읽는다 — 연도 오기를 판정하는 증거."""
    out: list[tuple[dt.date, str]] = []
    for m in _DATED_WEEKDAY.finditer(body):
        try:
            date = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            continue
        weekday = m.group(4) or m.group(5)
        if weekday:
            out.append((date, weekday))
    return out


def _correct_typo_year(value: str | None, body: str, posted: dt.date | None) -> str | None:
    """1년 이상 미래인 날짜를 요일 표기와 대조해 1년 앞당긴다 — 증거가 없으면 그대로 둔다."""
    if not value or posted is None:
        return value
    try:
        date = dt.date.fromisoformat(value)
    except ValueError:
        return value
    if not _year_is_future(date, posted):
        return value
    prev = _shift_year(date, -1)
    if prev is None:
        return value
    evidence = _dated_weekdays(body)
    # 1) 같은 월·일의 요일 표기가 있으면 그것으로 판정한다
    same_day = [(d, w) for d, w in evidence if (d.month, d.day) == (date.month, date.day) and d.year == date.year]
    for _, weekday in same_day:
        if _weekday_char(date) == weekday:
            return value  # 적힌 해와 요일이 맞는다 — 오기가 아니다
        if _weekday_char(prev) == weekday:
            return prev.isoformat()
    # 2) 같은 해의 다른 날짜 요일로 그 해 전체가 오기인지 본다(장평중 12.23(수)·12.24(목) 사례)
    same_year = [(d, w) for d, w in evidence if d.year == date.year]
    if same_year:
        written_ok = sum(1 for d, w in same_year if _weekday_char(d) == w)
        prev_ok = sum(
            1
            for d, w in same_year
            if (shifted := _shift_year(d, -1)) is not None and _weekday_char(shifted) == w and _weekday_char(d) != w
        )
        if prev_ok and not written_ok:
            return prev.isoformat()
    return value


def future_date_suspect(value: object, *, posted_at: object = None) -> bool:
    """날짜가 게시일보다 1년 이상 뒤 — 공고문 연도 오기 후보(요일로 확인하지 못한 경우 포함)."""
    posted = _as_date(posted_at)
    if posted is None or not value:
        return False
    try:
        date = dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return False
    return _year_is_future(date, posted)


def _period_bounds(
    match: re.Match[str], *, body: str = "", default_year: object = None
) -> tuple[str | None, str | None]:
    """_PERIOD 매치 → (시작일, 끝일).

    * 시작 날짜에 해가 없으면 끝 날짜의 해 → 게시일/문서의 해 순으로 물려받는다.
    * 해를 어디에서도 찾지 못하면 날짜를 만들지 않는다 — 부르는 쪽이 '기간 확인'으로 둔다.
    * 끝이 시작보다 앞서면 해를 넘긴 구간이다(12. 30. ~ 1. 5.).
    * 게시일보다 1년 이상 뒤인 날짜는 요일 표기와 대조해 1년 앞당긴다(공고문 연도 오기, 2026-12-19).
    """
    start_year = match.group(1)
    end_year = match.group(4)
    if not start_year and not end_year:
        start_year = _inherit_year(body, match.start(), default_year) or None
    year = start_year or end_year or ""
    start = ymd(f"{year}.{match.group(2)}.{match.group(3)}") if year else None
    if not start:
        return None, None
    end = ymd(f"{end_year or start[:4]}.{match.group(5)}.{match.group(6)}")
    if end and end < start:
        # 끝이 시작보다 앞서면 해를 넘긴 구간이다(12. 30. ~ 1. 5.). 어느 쪽 해를 물릴 수밖에 없었는지에 따라
        # 끝을 다음 해로 올리거나(시작의 해를 알 때) 시작을 전 해로 내린다(끝의 해만 적혔을 때).
        shift = -1 if (end_year and not match.group(1)) else 1
        try:
            if shift < 0:
                start = dt.date.fromisoformat(start).replace(year=dt.date.fromisoformat(start).year - 1).isoformat()
            else:
                end = dt.date.fromisoformat(end).replace(year=dt.date.fromisoformat(end).year + 1).isoformat()
        except ValueError:
            pass
    posted = _as_date(default_year)
    if posted is not None:
        start = _correct_typo_year(start, body, posted)
        end = _correct_typo_year(end, body, posted)
    return start, end


def parse_period(
    text: object, *, posted_at: object = None, default_year: object = None
) -> tuple[str | None, str | None]:
    """본문에서 '신청기간 2026. 3. 5. ~ 2026. 12. 15.' 같은 구간을 찾는다.

    정정 공고에 '변경 전'·'변경 후'가 함께 있으면 '변경 후' 구간을 쓴다(2026-12-10).
    posted_at(게시일)은 해가 빠진 표 행에 물려줄 연도의 첫 후보다.
    """
    body = clean(text)
    section, amended = _current_section(body)
    match = _best_period(section)
    if not match and amended:
        # '변경 후' 구간에 기간 표기가 없으면 원문 전체로 돌아간다(구간이 다른 내용일 수 있다)
        match = _best_period(body)
        section = body
    if not match:
        return None, None
    year = default_year if default_year is not None else posted_at
    return _period_bounds(match, body=section, default_year=year)


# 사례·예시 문장의 "…까지" — 경력 산정 예시 속 날짜를 마감일로 읽지 않는다 (2026-12-26 gne_biz:20260921090459902).
#   "◼ A학교 2013.3.1.~ 2014.2.28.까지 (기간제, 대체 등) 1년 근무 후 퇴사"
#   "◼ 2014.3.1.~ 2021.2.28.까지 기간제, 대체 등으로 경력 7년 보유"
#   "◼ … 2024.3.1.~ 2025.2.28.(1년)까지 휴직 경력이 있을 경우"
#   "2023.2.28.까지의 점수 인정"
# 앞 60자와 뒤 30자만 본다 — 앞뒤 문맥이 사례(학교 이름·예시·근무 후 퇴사·휴직 경력)이면 건너뛴다.
_EXAMPLE_BEFORE = re.compile(r"A학교|B학교|C학교|예시|사례|근무\s*후|재직\s*후")
_EXAMPLE_AFTER = re.compile(r"기간제|대체\s*등|근무\s*후|재직\s*후|퇴사|휴직\s*경력|경력\s*\d+\s*년")


def _example_deadline(target: str, match: re.Match[str]) -> bool:
    """사례·예시 문장의 '…까지'인가 — 마감일이 아니라 경력·근무 기간을 적은 예시다."""
    after = target[match.end(): match.end() + 30]
    if after.lstrip().startswith("의"):
        return True  # "2023.2.28.까지의 점수 인정" — 기한이 아니라 기준일이다
    if _EXAMPLE_AFTER.search(after):
        return True
    before = target[max(0, match.start() - 60): match.start()]
    return bool(_EXAMPLE_BEFORE.search(before))


# 일정 안내의 '…까지' — 마감이 아니라 시각 안내다 (2026-12-29 gne_job:20261228090916163).
#   "1. 면접시험 일시: 2027. 1. 9.(토) 08:30까지 입실 완료"          ← 면접 일정(마감 아님)
#   "- … 대상자는 2027. 1. 4.(월) 16:00까지 경력증명서를 제출"      ← 제출 기한(마감)
# clean() 이 줄바꿈을 합치므로 글자 창으로 본다 — 앞 60자·뒤 30자 안에 면접·시험·입실 같은 일정 낱말이 있고
# 마감·제출·접수 같은 기한 낱말이 없으면 건넌다.
_SCHEDULE_CONTEXT = re.compile(r"면접|시험|입실|발표|전형|설명회")
_DEADLINE_CONTEXT = re.compile(r"마감|제출|접수|신청|청구|기한|도착분")


def _schedule_deadline(target: str, match: re.Match[str]) -> bool:
    """면접·시험 일정의 '…까지'인가 — 마감일이 아니라 일정 시각이다."""
    context = target[max(0, match.start() - 60): match.start()] + " " + target[match.end(): match.end() + 30]
    if _DEADLINE_CONTEXT.search(context):
        return False
    return bool(_SCHEDULE_CONTEXT.search(context))


def _first_deadline(target: str) -> re.Match[str] | None:
    """사례 문장·면접 일정을 뺀 첫 마감 표기."""
    for match in _DEADLINE.finditer(target):
        if _example_deadline(target, match) or _schedule_deadline(target, match):
            continue
        return match
    return None


def parse_deadline(text: object, *, posted_at: object = None, default_year: object = None) -> str | None:
    """본문에 적힌 마감일 — "…까지"·"마감:" 꼴, 또는 "… ~ 12.10.(목) 16:00까지" 구간의 끝."""
    body = clean(text)
    section, amended = _current_section(body)
    year = default_year if default_year is not None else posted_at
    for target in ((section, body) if amended else (body,)):
        match = _first_deadline(target)
        if match:
            if match.group(1):
                iso = ymd(f"{match.group(1)}.{match.group(2)}.{match.group(3)}")
            else:
                iso = ymd(f"{match.group(4)}.{match.group(5)}.{match.group(6)}")
            return _correct_typo_year(iso, target, _as_date(year))
        # 구간이 "까지"로 닫히면 그 끝이 마감이다 — 부일전자디자인고 "채용공고: 2026. 12. 4.(금) ~ 12.10.(목) 16:00까지"
        period = _best_period(target)
        if period and _UNTIL_AFTER_PERIOD.match(target[period.end():]):
            return _period_bounds(period, body=target, default_year=year)[1]
    return None


# 신청 기간을 가리키는 낱말 — 첨부 공고문에서 기간을 고를 때도 이 라벨이 붙은 구간만 신청 기간이다
_APPLY_HINTS = ("접수", "신청", "원서", "모집", "응모", "공모")


def parse_application_period(
    text: object, *, posted_at: object = None, default_year: object = None
) -> tuple[str | None, str | None]:
    """**접수·신청** 라벨이 붙은 기간만 — 계약·사업·적용 기간은 신청 기간이 아니다.

    게시판 본문이 "※ 세부내용 첨부파일 확인" 뿐이고 표는 공고문(HWPX)에만 있는 글이 있다.
    그런 글은 본문에서 기간을 못 읽어 '상시'로 남았는데, 첨부에서 읽을 때는 라벨을 보고 고른다
    (2026-12-10 유아놀이상담사·부산알로이시오초).
    """
    body = clean(text)
    year = default_year if default_year is not None else posted_at
    section, amended = _current_section(body)
    for target in ((section, body) if amended else (body,)):
        for match in _PERIOD.finditer(target):
            # 라벨 창을 항목 경계부터 넓게 본다 — "응시원서 접수" 머리글 아래 "가. 기간: …"
            label = _label_window(target, match)
            # 계약·근무·채용 라벨이면 신청 기간이 아니다 (2026-12-23)
            if _is_term_label(label):
                continue
            if any(word in label for word in _APPLY_HINTS):
                return _period_bounds(match, body=target, default_year=year)
        # 구간(~)이 아니라 한쪽 날짜 + "까지" — "원서는 12월 11일 13시까지" (2026-12-27 pen_job:1185851)
        for match in _SINGLE_UNTIL.finditer(target):
            label = _label_window(target, match)
            if _is_term_label(label):
                continue
            if any(word in label for word in _APPLY_HINTS):
                single_year = match.group(1) or _inherit_year(target, match.start(), year)
                end = ymd(f"{single_year}.{match.group(2)}.{match.group(3)}") if single_year else None
                if end:
                    return None, end
    return None, None


def recruit_status(start: str | None, end: str | None, today: dt.date | None = None) -> str:
    """open(진행) · soon(7일 안 마감) · closed(마감) · unknown(기간 없음)."""
    today = today or dt.date.today()
    if start and today < dt.date.fromisoformat(start):
        return "soon" if (dt.date.fromisoformat(start) - today).days <= 7 else "unknown"
    if end:
        end_date = dt.date.fromisoformat(end)
        if today > end_date:
            return "closed"
        return "soon" if (end_date - today).days <= 7 else "open"
    return "open"


_CONTRACT_AUDIENCE = ("기간제교원", "기간제 교원", "교육공무직", "공무직", "계약제교원", "무기계약")
# 2026-12-22: 대상 이름이 주제를 이겨 자료형(지침) 글이 기간제·공무직에 쏠렸다.
#   ice_labor:3378604 "교육공무직원(특수운영직군 포함) 특별휴가(장기재직휴가) 운영 방안 변경" → 복무·휴가
#   ice_labor:3378603 "노동절 등 교육공무직원(특수운영직군 포함) 복무 및 보수" → 복무·휴가
#   ice_labor:3363913 "…교원단체총연합회 2025년 교섭.협의 합의서" → 연수·자격
#   ("교육공무직원 맞춤형복지제도 운영계획" → 기간제·공무직 은 그대로 둔다 — 주제 우선 목록에 없다)
# 채용·모집 글("기간제교원 채용(병가 대체)")은 주제 낱말이 있어도 기간제·공무직을 먼저 본다.
_TOPIC_FIRST = (
    (re.compile(r"특별\s*휴가|장기\s*재직\s*휴가|연가|병가|분만\s*휴가|복무"), "복무·휴가"),
    (re.compile(r"교섭|합의서|연수"), "연수·자격"),
)
_RECRUIT_TITLE = re.compile(r"채용|모집|선발|임용|구인|공모")
# 모집·채용 글의 직종 낱말 — 소스 기본 분류가 채용 허브(기간제·공무직)인 게시판에서
# "○○사 모집" 꼴은 그 자리에 둔다. 2026-12-10: 유아놀이상담사 모집이 본문의 '상담' 낱말에 밀려
# 제휴·생활로 공개됐다(본문에 '상담'이 열 번 넘게 나오는 채용 공고다).
_RECRUIT_NOUN = (
    "상담사", "강사", "실무사", "교사", "조리사", "사서", "영양사", "보건", "행정원",
    "운전원", "경비원", "당직", "시설관리", "배움터지킴이", "돌봄", "튜터", "코디네이터",
)


def classify(title: str, body: str = "", default: str = "") -> str:
    """제목·본문 키워드 점수로 6분류 중 하나. 아무 단서도 없으면 default, 그것도 없으면 맞춤형복지.

    제목이 특정 대상을 앞세우면("교육공무직원 맞춤형복지") 그 대상 분류를 먼저 고른다 —
    같은 맞춤형복지라도 이 지침은 기간제·공무직에게만 적용되기 때문이다.
    """
    title_text = clean(title)
    body_text = clean(body)[:4000]
    # 자료형·지침 글은 대상 이름보다 주제(복무·휴가, 교섭·합의서, 연수)를 먼저 본다 (2026-12-22)
    if not _RECRUIT_TITLE.search(title_text):
        for pattern, category in _TOPIC_FIRST:
            if pattern.search(title_text):
                return category
    if any(word in title_text for word in _CONTRACT_AUDIENCE):
        return "기간제·공무직"
    # 채용 게시판(기본 분류가 기간제·공무직)의 "○○사 모집" — 본문 키워드 점수보다 소스 기준이 먼저다
    if default == "기간제·공무직" and "모집" in title_text and any(word in title_text for word in _RECRUIT_NOUN):
        return "기간제·공무직"
    scores: dict[str, int] = {}
    for category, words in CATEGORY_KEYWORDS.items():
        score = 0
        for word, weight in words:
            if word in title_text:
                score += weight * 3
            elif word in body_text:
                score += weight
        if score:
            scores[category] = score
    if not scores:
        return default or "맞춤형복지"
    best = max(scores.values())
    for category in PRIORITY:
        if scores.get(category) == best:
            return category
    return default or "맞춤형복지"


def split_sentences(text: str, limit: int = 3) -> list[str]:
    """줄바꿈·문장부호로 나눈 짧은 문장 — 요약 재료.

    * 날짜 속 마침표("2026. 12. 4.") 뒤에서는 자르지 않는다 — 예전에는 "접수 기간: 2026." 에서 끊겼다.
    * 번호·괄호로 시작하는 토막("31.(1년, 기간제)")은 앞 문장의 꼬리다 — 문장으로 세지 않는다.
    """
    lines: list[str] = []
    for chunk in _SENTENCE_BREAK.split(text):
        line = clean(chunk)
        if _FRAGMENT_HEAD.match(line):
            continue
        if 12 <= len(line) <= 180 and not line.startswith(("|", "○", "❍", "-")):
            lines.append(line)
        if len(lines) >= limit:
            break
    return lines


def unique(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = clean(item)
        if key and key not in seen:
            seen.add(key)
            out.append(key)
    return out


# 첫 문장이 끝나는 곳 — '…합니다.' 뒤, 또는 번호 달린 항목("1.", "２.", "①") 앞.
#   날짜 속 마침표("2026. 12. 4.")는 [다요까] 뒤가 아니라서 여기서 자르지 않는다.
_SENTENCE_END = re.compile(r"(?<=[다요까])\.(?=\s|$)")
_NUMBERED_CUT = re.compile(r"\s+\d{1,2}\s*[.)]\s+|[\u2460-\u2473]\s*")
# 문장이 끝나는 자리 — "…합니다." 뒤, 또는 줄바꿈. 날짜 속 마침표("2026.") 뒤는 문장 끝이 아니다.
_SENTENCE_BREAK = re.compile(r"(?<=[.다요음임함])(?<!\d\.)\s+|\n+")
# 번호·괄호로 시작하는 앞 문장의 꼬리 토막 — "31.(1년, 기간제)"
_FRAGMENT_HEAD = re.compile(r"^\d{1,4}\s*[.)]")
# 끝에 남은 머리말 조각 — "… 공고합니다. 접수 기간:" 처럼 값이 빠진 라벨
_LEAD_TAIL_LABEL = re.compile(r"(?:[가-힣]{1,10}(?:\s+[가-힣]{1,10}){0,2}\s*[:：])\s*\d{0,4}\s*[.)]?$")


def tidy_lead(text: object, *, max_chars: int = 260) -> str:
    """게시판 본문을 리드 문장으로 — 첫 문장만, 번호 목록·라벨 조각은 걷어낸다.

    채용 공고 본문은 "채용 계획을 다음과 같이 공고합니다. 1. 접수 기간: 2026. 12. 4. … 2. 접수 방법: …"
    처럼 한 줄에 번호 항목이 이어져, 그대로 잘라 쓰면 리드가 "… 31.(1년, 기간제)"·"접수 기간: 2026."
    같은 토막으로 끝났다(2026-12-07 점검). 문장 하나로 끝내고, 20자가 안 되면 원문을 그대로 둔다.
    """
    plain = clean(text)
    if not plain:
        return ""
    ends = [m for m in (_SENTENCE_END.search(plain), _NUMBERED_CUT.search(plain)) if m]
    if ends:
        first = ends[0]
        cut = first.end() if first.re is _SENTENCE_END else first.start()
        plain_out = plain[:cut].strip()
    else:
        plain_out = plain
    plain_out = _LEAD_TAIL_LABEL.sub("", plain_out).strip(" ,;·")
    plain_out = strip_filler(plain_out)
    if len(plain_out) > max_chars:
        plain_out = plain_out[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;·") + "…"
    if len(plain_out) < 20:
        return plain[:max_chars]
    return plain_out


# ── 원문 상투어·제목 중복 걷어 내기 ───────────────────────────
#
# 2026-12-12 점검: `/latest`·`/open` 카드 리드가 원문 그대로였다.
#   “2027학년도 대명여자고등학교 기간제교사 및 시간강사 채용 공고 ※ 기타 자세한 사항은 공고문을 참조바랍니다.”
# 제목을 한 번 더 쓰고, 끝에 '공고문 참조'만 붙은 문장이라 카드가 정보를 주지 못했다(리드가 원문 그대로인 글 23%).
# 상투어는 문장 어디에나 올 수 있어(중간에 붙는 공문도 있다) **낱말 덩어리만 걷어 내고** 나머지는 살린다.
_FILLER_PATTERNS = (
    # “※ 기타 자세한 사항은 공고문을 참조바랍니다.” · “세부 내용은 붙임 참고하세요”
    re.compile(
        r"(?:※|☞|◈|●|○|\*)?\s*(?:기타\s*|그\s*밖\s*|그\s*외\s*)?(?:자세한|세부|구체적인)\s*(?:사항|내용|일정)"
        r"[^.。\n]{0,40}?(?:참조|참고|확인)\s*(?:하시기\s*)?(?:바랍니다|바람|하세요|하십시오|주시기\s*바랍니다)?"
    ),
    # “붙임과 같이 안내드립니다” · “첨부파일 참고” — 앞의 목적격 조사(을·를)까지 같이 걷어 낸다(“매뉴얼을 .” 방지)
    re.compile(r"(?:[을를]\s*)?(?:※|☞|\*)?\s*(?:붙임|첨부(?:\s*파일)?)\s*(?:과|와|을|를|대로|의)?\s*(?:같이|참고|참조)[^.。\n]{0,20}"),
    # 끝에 남는 첨부 수 표기 — “…채용 공고 1부.”
    re.compile(r"\s*[（(]?\s*\d{1,2}\s*부\s*[)）]?\s*[.。]?\s*$"),
)
# 비교할 때 무시하는 글자 — 띄어쓰기·문장부호만 다른 중복을 같은 말로 본다
_IGNORED = re.compile(r"[\s.,·ㆍ\-–—()\[\]{}<>「」『』:;'\"!?※☞*]")


def _squash(value: str) -> str:
    """띄어쓰기·문장부호를 지운 비교용 문자열."""
    return _IGNORED.sub("", value)


# 요약을 제목과 비교할 때 무시하는 낱말 — 어디에나 붙는 공문 낱말
_TITLE_STOPWORDS = frozenset(
    "공고 안내 안내문 안내드립니다 안내합니다 자료 공지 게시 게시글 부 명 등 및 관련 첨부 붙임 위 건 내역 내용 사항"
    " 대하여 대해 드립니다 합니다 입니다 알림 알려드립니다 공문 시행 건의 안".split()
)


def _words(value: str) -> set[str]:
    """낱말 묶음 — 한글·영문 2자 이상, 숫자는 4자리(연도)만."""
    return {
        word for word in re.findall(r"[가-힣A-Za-z]{2,}|\d{4}", value) if word not in _TITLE_STOPWORDS
    }


def _only_title_words(body: str, name: str) -> bool:
    """body 가 제목 낱말만 다시 나열한 것인가 — 그런 문장은 요약이 아니다."""
    words = _words(body)
    if not words:
        return True
    title_words = _words(name)
    if not title_words:
        return False
    return all(any(word in title for title in title_words) for word in words)


def strip_filler(value: object) -> str:
    """원문 상투어(공고문 참조·붙임 참고)를 걷어 낸 문장 — 없으면 빈 문자열.

    낱말 덩어리만 지우고 남은 문장은 그대로 둔다 — “접수는 12월 17일까지입니다. ※ 자세한 사항은 붙임 참조”
    → “접수는 12월 17일까지입니다.”
    """
    out = clean(value)
    if not out:
        return ""
    for pattern in _FILLER_PATTERNS:
        out = pattern.sub(" ", out)
    out = re.sub(r"\s+([.。])", r"\1", clean(out))  # “매뉴얼 .” → “매뉴얼.”
    return out.strip(" ,;·ㆍ-–—|:：")


def _cut_prefix(body: str, name: str) -> str:
    """body 머리에 name 이 (띄어쓰기·문장부호만 다르게) 있으면 그만큼 잘라 낸다."""
    target = _squash(name)
    if not body or len(target) < 2:
        return body
    consumed = 0
    for index, char in enumerate(body):
        if not _IGNORED.match(char):
            consumed += 1
        if consumed >= len(target):
            head = _squash(body[: index + 1])
            if head.startswith(target):
                return body[index + 1 :].lstrip(" ,;·ㆍ-–—|:：")
            return body
    return body


def tidy_summary(value: object, *, title: object = "", max_chars: int = 300) -> str:
    """카드·검색에 쓰는 요약 — 상투어·제목 중복을 걷어 내고, 남는 게 없으면 빈 문자열.

    2026-12-12 점검(카드 리드가 원문 그대로인 글 23%):
      · “2027학년도 대명여자고등학교 … 채용 공고 ※ 기타 자세한 사항은 공고문을 참조바랍니다.”
        → 제목을 되풀이하고 '공고문 참조'만 붙어 **아무 정보도 없다**. 제목만 남으면 빈 문자열로 돌려
        부르는 쪽(파이프라인)이 첨부 요약·지원대상으로 대신하게 한다.
      · “2027학년도 남성여자고등학교 기간제교사 채용 공고 2027학년도 남성여자고등학교 … 공고1부.”
        → 같은 제목이 두 번 + '1부.' → 빈 문자열.
    짧아도 제목과 겹치지 않는 요약(“지침”·“기간제·공무직 자료”)은 그대로 둔다 — 있는 정보를 지우지 않는다.
    """
    body = strip_filler(value)
    name = clean(title)
    cut = False
    for _ in range(3):
        if not body:
            break
        trimmed = _cut_prefix(body, name) if name else body
        if trimmed == body:
            break
        cut = True
        body = strip_filler(trimmed)
    body = clean(body).lstrip(" ,;·ㆍ-–—|:：")
    if not _squash(body):
        return ""
    # 제목을 걷어 내고 남은 게 몇 글자뿐이면 제목 + 상투어였던 것 — 요약으로 쓰지 않는다
    if cut and len(_squash(body)) < 15:
        return ""
    # 제목 낱말만 다시 나열한 문장(“… 채용 공고”·“(3차) 공고” 코드)도 요약이 아니다
    if name and _only_title_words(body, name):
        return ""
    if len(body) > max_chars:
        body = body[: max_chars - 1].rsplit(" ", 1)[0].rstrip(" ,;·") + "…"
    return body


def summary_from_guide(guide: Any, *, title: object = "", max_chars: int = 300) -> str:
    """요약(summary)이 빈 글의 카드·API 요약을 이미 만든 guide 안의 말로만 채운다 (2026-12-28).

    왜: `goegn_help:1358668`(경기도교육감 소속 교육공무직원 복무제도 안내)은 AI 가 해설(guide)만 쓰고
    summary 를 비워 두어(null) 공개 66건 중 유일하게 `/api/programs` 의 `요약` 이 빈 글이 됐다.
    guide 에는 이미 첨부 공고문을 정리한 `attachment_summary`(2~3문장)와 `headline`·`quick` 이 있다 —
    **새 사실을 만들지 않고** 그 안의 문장만 고른다.
      1) guide.attachment_summary — tidy_summary 로 상투어만 걷어 내고 쓴다
      2) 없으면 headline + quick.who 한 문장
    둘 다 없으면 빈 문자열 — 호출부가 공개 전 가드(ai_refine.apply)로 막는다.
    """
    if not isinstance(guide, dict):
        return ""
    attachment = tidy_summary(guide.get("attachment_summary") or "", title=title, max_chars=max_chars)
    if attachment:
        return attachment[:max_chars]
    headline = clean(guide.get("headline") or "")
    quick = guide.get("quick") if isinstance(guide.get("quick"), dict) else {}
    who = clean(quick.get("who") or "")
    when = clean(quick.get("when") or "")
    parts = []
    if headline:
        parts.append(headline if headline[-1] in ".!?。！？" else f"{headline}.")
    if who:
        parts.append(f"대상은 {who}.")
    text = " ".join(parts).strip() or when
    if len(text) > max_chars:
        text = text[: max_chars - 1].rsplit(" ", 1)[0].rstrip(" ,;·") + "…"
    return text
