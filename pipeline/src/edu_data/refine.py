"""2차 가공 — 게시글·첨부 본문에서 교직원이 먼저 찾는 값을 뽑아 해설(guide)로 만든다.

교육청 게시판 글은 공고문이 아니라 지침·운영계획인 경우가 많다. 그래서 "지원 한도·금리"가 아니라
다음 다섯 가지를 뽑는다.

  quick          누가 · 얼마 · 언제 · 어디서 (상단 4칸)
  checklist      대상 문장을 질문으로 바꾼 확인 목록
  documents      준비서류(제출서류·붙임 서식)
  mistakes       놓치기 쉬운 점(마감·이월·환수·중복)
  faq            기간·문의처럼 반복해서 묻는 것 — **본문에 있는 값만**
  forms          첨부 서식 다운로드 링크 (guide.forms)
  practice       실무 체크포인트 — 결재선·단계·서류·시기·NEIS 경로 (guide.practice)

규칙 기반이라 키 없이 CI 에서 돈다. 못 뽑은 칸은 비워 두고 화면에서 숨긴다 — 추측값을 만들지 않는다.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
import json
import re
from pathlib import Path
from typing import Any

from . import quality
from . import plain as plaintext
from .models import rule_text

# 2 — 2026-12-05: 첨부 앞 3줄(목차)을 요약으로 쓰던 것을 걷어내고 표시용 발췌(attachment_excerpt)를 넣었다.
# 3 — 2026-12-06: 실무 체크포인트 추출을 고쳤다(절차 제목 아래 불릿 묶음 · 변경사항 표/목차 줄/두 칸 ⇨ 배제 ·
#     practice_text 구간 점수). 이미 공개된 글도 DB의 practice_text 로 다시 만들어 절차가 채워지게 한다 —
#     새 결과에 절차가 없으면 merge_guide 가 옛 절차를 그대로 남긴다.
#     버전이 다른 해설은 대기열(pipeline.needs_refine)이 다시 만든다.
# 4 — 2026-12-07: 채용 공고(pen_job·gne_job)에서 ① '언제' 칸이 표 행을 통째로 덤프하던 것을 접수기간 구간만
#     뽑게 하고 ② 면접·전형 일정이 '누가'(자격) 칸에 섞이던 것을 quick.schedule 로 분리했다.
#     해설 버전이 다르면 대기열이 다시 만들므로, 이미 공개된 채용 공고도 다음 반영에서 고쳐진다.
GUIDE_VERSION = 4
PRACTICE_VERSION = 1
# 실무 체크포인트에 담는 제출서류 상한 — 2027-01-02: 예전 8개 상한이 채용 공고의 최종합격자 제출서류
# 7종(호봉획정 신청서·동의서·검사확인서 등)을 잘라 버렸다(pen_job:1188319, 15종 중 8종만 배포).
# 웹 web/lib/practice.ts 의 LIMITS.docs 와 같은 값으로 맞춘다.
PRACTICE_DOCS_MAX = 16

_SPACES = re.compile(r"[ \t\u00a0]+")
_PAGE_NO = re.compile(r"^(?:-\s*\d+\s*-|\d+\s*/\s*\d+|page\s*\d+|\d{1,3})$", re.I)
# 목차 줄의 꼬리 쪽번호 — "적용 대상자 1" 에서 라벨 "적용 대상" 뒤에 남는 "자 1" 같은 조각
_TOC_TAIL = re.compile(r"^\D{0,4}\s*\d{1,3}$")
_BULLET = re.compile(r"^(?:[○◦❍•·∙▶▷❏☞◇◆□■◈※*\-–—✔✓‣ㅁ]|[①-⑳]|[가-하][.)]|\d{1,2}[.)])\s*")
_DATE = re.compile(r"20\d{2}\s*[.\-/년]\s*\d{1,2}\s*[.\-/월]\s*\d{1,2}")
_PLACEHOLDER = {
    "첨부파일", "첨부파일없음", "첨부없음", "해당없음", "없음", "서식", "붙임", "별첨",
}
_FORM_EXT = (".hwp", ".hwpx", ".hml", ".pdf", ".docx", ".xlsx", ".pptx", ".zip", ".alz")

# ── 함정(mistakes) 판정 ─────────────────────────────────────
# 낱말이 아니라 문장 모양을 본다. 조문·정의·목차·표 조각은 낱말('제외'·'반드시')이 있어도 함정이 아니다.
_STATUTE_HINT = re.compile(r"제\s*\d+\s*(?:조|항|호)|각\s*호|「[^」]{2,30}」")
_TOC_LINE = re.compile(r"[·.]{3,}|\s\d{1,3}\s*$")
_QA_LINE = re.compile(r"^(?:문|Q|질문|답변)\s*\d*\s*[.．):：]")
_PITFALL_DEF = re.compile(
    r"(?:을|를)\s*말한다|(?:로|으로)\s*(?:계산|산정|나누)한다|(?:을|를)\s*(?:정한다|규정한다)|"
    r"(?:을|를)\s*명할\s*수\s*있다|에?\s*따른다"
)
# 문장이 끝난 모양 — "…등을 제외한"·"…통상임금으" 처럼 잘린 표 조각을 거른다
_PITFALL_END = re.compile(
    r"(?:다|요|함|음|됨|불가|가능|없음|있음|필요|유의|주의|바람|것|습니다|입니다|됩니다|아님|않음|권고|요망|금지|제한)[.。]?$"
)
# 놓치면 손해가 되는 낱말만 — 기한·이월·환수·중복·미사용·불인정·감액·증빙 누락·대상 제외
_PITFALL_CUES = re.compile(
    r"마감|기한\s*(?:내|까지)|이월|미사용|불용|환수|회수금|"
    r"중복\s*(?:지급|가입|보상|수급|배정|청구|신청)|"
    r"불인정|인정되지\s*않|감액|삭감|초과\s*사용|"
    r"(?:적용|대상|지급|지원|청구)\s*제외|"
    r"지급\s*불가|사용\s*불가|청구\s*불가|신청\s*불가|인정\s*불가|"
    r"(?:서류|서식|서명|날인|기재|제출|첨부|증빙)[^.!?]{0,10}누락|누락[^.!?]{0,10}(?:서류|서식|기재|제출)"
)
# 막아 주는 문장("삭감하여서는 아니 된다")은 함정이 아니다
_PITFALL_PROTECT = re.compile(
    r"(?:마감|이월|환수|중복|미사용|불용|불인정|감액|삭감|제외|제한)[^.!?]{0,12}"
    r"(?:하지\s*아니한다|하지\s*않는다|하여서는\s*아니|되지\s*않는다|아니\s*된다)"
)
# 문장이 중간에서 잘려 시작하는 표 조각
_FRAGMENT_START = re.compile(r"^(?:여|며|서|로|을|를|에서|으로|등을|등의|및|또는|하며|하고|되어)\s|[가-힣]{2,4}(?:하거나|하며|하고|되거나)\s*[,，]")
# 기관·처분의 의무를 적은 제도 설명 문장 — 교직원이 놓칠 함정이 아니다
_RULE_SUBJECT = re.compile(r"^(?:교육청|사용자|허가권자|위원회|사업주|기관|조합|노동조합|감봉|징계|파면|해임|면직)\s*[은는이가]\s")
# 막아 주거나 권리를 주는 문장("등록은 불요"·"이월하여 사용 가능")은 함정이 아니다
_PITFALL_SOFT = re.compile(r"불요|이월(?:하여|해서)?\s*사용\s*(?:가능|할\s*수\s*있)")
# `자율항목 복지점수 청구 마감: 2026. 12. 15.` 처럼 라벨:값 꼴은 기한일 때만 함정으로 본다
_PITFALL_LABEL = re.compile(r"^([^:：]{2,40})[:：]\s*\S")
_DEADLINE = re.compile(r"마감|기한\s*(?:내|까지)")
_EXPIRY = re.compile(r"이월|미사용|불용|환수|초과\s*사용")
# 사례·예시 문장 — "(사례1)", "09:10분 출근 : 유연근무 신청 불가" 처럼 지침에 든 예시는 함정 칸이 아니다
_EXAMPLE_LINE = re.compile(r"^\s*\(?\s*(?:사례|예시)\s*\d*\s*\)?|^\s*\d{1,2}\s*:\s*\d{2}")
# 요약으로 쓰면 정보가 0인 공문 상투어 — "…을 붙임과 같이 안내드립니다"
_HOLLOW_SUMMARY = re.compile(
    r"붙임(?:과|과|\s*및)?\s*같이|붙임\s*참고|첨부(?:와|\s*및)?\s*같이|첨부\s*참고|"
    r"탑재|게시(?:하였|했)습니다|안내\s*(?:드립니다|합니다|하여\s*드립니다)|참고하시기\s*바랍니다"
)
# 요약으로 쓸 만한 문장 모양 — 문장이 끝난 줄만
_SUMMARY_END = re.compile(r"(?:다|요|함|음|됨|까|죠|습니다|입니다|됩니다)\s*[.。]?$")


def _clean(value: object) -> str:
    return _SPACES.sub(" ", str(value or "")).strip()


def _lines(text: str) -> list[str]:
    out: list[str] = []
    for raw in (text or "").splitlines():
        line = _clean(raw)
        if not line or _PAGE_NO.match(line):
            continue
        out.append(line)
    return out


def _strip_bullet(line: str) -> str:
    return _BULLET.sub("", line).strip()


# '누가' 칸을 찾는 라벨 — 띄어 쓴 표기와 붙여 쓴 표기를 모두 본다
# 긴 라벨을 먼저 둔다 — "적용 대상자"가 "적용 대상"으로 잘리면 값이 "자 중 근무경력…"이 된다
TARGET_LABELS = (
    "적용 대상자", "지원 대상자", "신청 대상자",
    "적용 대상", "지원 대상", "신청 대상", "적용대상", "지원대상", "신청대상", "대상자", "대상",
)

# 라벨이 아니라 **조문 문장**으로 적는 자료가 있다 — 내규·규칙이 그렇다.
#   제2조(적용범위) 이 지침의 적용대상 기관은 제주특별자치도교육청(이하 “도교육청”이라 한다)으로 한다.
# 위 줄은 라벨로 시작하지도, `적용대상:` 꼴도 아니라 '누가' 칸이 비었고, 그래서 제주 당직근무 시행내규가
# 자료형 공개 기준(적용대상 또는 적용기간 1칸)을 못 넘겨 보류됐다(2026-12-06).
_TARGET_SENTENCE = re.compile(
    r"적용\s*(?:대상|범위)\s*(?:기관|대상자|자|학교|기관·학교)?\s*(?:은|는)\s*(?P<value>[^.\n()]{2,60})"
)
# 문장 꼬리 — "…으로 한다", "…라고 본다"
_SENTENCE_TAIL = re.compile(r"\s*(?:으로|라고|이라)?\s*(?:한다|정한다|본다|말한다|규정한다)\s*$")
_SENTENCE_EMPTY = re.compile(r"^(?:다음|아래|각\s*호|같다)")


# ── 글 유형(공고형 · 자료형 · 서식형) ─────────────────────────
# 교육청 게시판 글은 신청 공고만이 아니다. 지침·운영계획·단체협약 해설·내규처럼 "읽고 기준을 확인하는"
# 자료가 대부분이다. 유형을 나누지 않으면 ① 공고형 공개 기준(4칸 중 2칸)이 자료형까지 막아
# 적용대상·적용기간만 적힌 지침이 영영 공개되지 않고 ② 검색 제목이 모두 "대상·기간·지원내용"이 되며
# ③ 상세의 기간 칸이 자료형에도 "신청 기간"으로 보인다(2026-12-05 실제 화면 확인).
DOC_NOTICE = quality.DOC_NOTICE
DOC_MATERIAL = quality.DOC_MATERIAL
DOC_FORM = quality.DOC_FORM

# 자료형 제목에 흔히 붙는 말 — 지침·기준·해설·계획 문서다(웹 lib/doc-type.ts 와 같은 목록을 쓴다)
# 2026-12-28: 합의서·회의결과·운영방안 추가 — `ice_labor:3363913`(교섭·합의서) · `cbe_labor:1577436`(회의결과) ·
# `goegn_help:1413769`(운영방안) 이 `기간 확인` 공고형으로 남아 있던 것을 자료형으로 보낸다.
_MATERIAL_CORE = (
    r"(지침|운영\s*계획|운영계획|업무\s*처리|업무처리|처리\s*기준|처리기준|매뉴얼|편람|내규|"
    r"규정|협약|가이드\s*라인|가이드라인|해설|이행\s*계획|질의\s*응답|"
    r"안내서|지급\s*기준|산정\s*기준|업무\s*요령|연수\s*자료|설명회|기준표|운영\s*사례|"
    r"합의서|회의\s*결과|회의결과|운영\s*방안|운영방안)"
)
_MATERIAL_TITLE = re.compile(_MATERIAL_CORE + r"|시행\s*계획")
# 채용 시험의 '시행계획'은 자료형 계획서가 아니라 공고다 — 제목에 채용·시험 낱말이 있으면
# 시행계획만으로 자료형으로 보내지 않는다 (2026-12-29 gne_job:20261228090916163
# "…채용 … 면접시험 시행계획"). 전보시행 계획처럼 채용과 무관한 것은 자료형 그대로다.
_MATERIAL_TITLE_CORE = re.compile(_MATERIAL_CORE)
_RECRUIT_EXAM_TITLE = re.compile(r"채용|채용시험|필기시험|면접시험")


def _is_material_title(title: str) -> bool:
    """자료형 제목인가 — 채용 시험의 '시행계획'은 공고형으로 둔다."""
    if not _MATERIAL_TITLE.search(title):
        return False
    if _RECRUIT_EXAM_TITLE.search(title) and not _MATERIAL_TITLE_CORE.search(title):
        return False
    return True
# "안내"는 자료형 제목에 흔하지만(`복무제도 안내`·`단체보험 청구 안내`) 공고형 제목에도 붙는다
# (`채용 안내`·`신청 안내`·`지원사업 안내`). 그래서 위 목록과 따로 두고, **공고형 낱말(_NOTICE_TITLE)이나
# 본문의 신청기간(_APPLY_PERIOD_HINT)이 없을 때만** 자료형으로 본다(2026-12-28).
#   · `goegn_help:1358668`(복무제도 안내) · `gew_welfare:1200264`(단체보험 청구 안내) → 자료형
#   · `2027년 ○○ 채용 안내` · `○○ 신청 안내` → 공고형 그대로
_ANNOUNCE_TITLE = re.compile(r"안내")
# 서식·양식 글 — "서식·작성요령" 꼬리표를 달고, 공고형 4칸을 요구하지 않는다
_FORM_TITLE = re.compile(r"(서식|양식|작성\s*요령|신청서\s*모음|붙임\s*\d*\s*(?:서식|양식))")
# 공고형 제목 — 자료형 낱말이 없을 때만 본다
_NOTICE_TITLE = re.compile(r"(모집|공모|접수|신청\s*안내|지원\s*사업|지원\s*계획|추천|선발|채용|공고)")
# 본문 모양 — 적용기간·적용대상만 있고 신청기간이 없으면 기준 문서다
_APPLY_SIGNAL = re.compile(r"(적용\s*기간|적용기간|적용\s*대상|적용대상|시행\s*기간|적용\s*시기)")
_APPLY_PERIOD_HINT = re.compile(r"(신청|접수|모집|응모|공모)\s*(?:기간|일정)")


def doc_kind(name: str, text: str = "") -> str:
    """글 하나의 유형 — 공고형(notice) · 자료형(material) · 서식형(form).

    제목이 먼저다(사람이 붙인 이름이 가장 정확하다). 제목에 단서가 없을 때만 본문 모양을 본다 —
    적용기간·적용대상만 있고 신청기간이 없는 글은 신청 공고가 아니라 기준 문서다.
    """
    title = _clean(name)
    body = text or ""
    if _FORM_TITLE.search(title) and not _is_material_title(title):
        return DOC_FORM
    if _is_material_title(title):
        return DOC_MATERIAL
    # 2026-12-28: "안내" 도 자료형 제목이다 — 단, 공고형 낱말이나 본문의 신청기간이 있으면 공고형
    if _ANNOUNCE_TITLE.search(title) and not _NOTICE_TITLE.search(title) and not _APPLY_PERIOD_HINT.search(body):
        return DOC_MATERIAL
    if _NOTICE_TITLE.search(title):
        return DOC_NOTICE
    if _APPLY_SIGNAL.search(body) and not _APPLY_PERIOD_HINT.search(body):
        return DOC_MATERIAL
    return DOC_NOTICE


# ── 지침에 적힌 명시적 마감일 ───────────────────────────────
# "청구 마감: 2026. 12. 15." 처럼 라벨과 날짜가 함께 적힌 줄. 이 줄이 있는데도 화면이
# "상시 신청 가능" 으로 보이면 교직원은 청구 시기를 놓친다(2026-12-05 실제 글에서 확인).
_DEADLINE_WORD = re.compile(r"마감|기한|마감일|마감일자|제출일|청구일|납부기한")
_DEADLINE_NOUNS = ("청구", "제출", "정산", "납부", "등록")
# 표 머리·목차에서 날짜와 함께 나오는 기간 라벨 — 마감일이 아니라 구간이다
_PERIOD_WORDS = ("적용기간", "적용 기간", "운영기간", "운영 기간", "사용기간", "청구기간", "신청기간", "신청 기간", "접수기간", "접수 기간")


def _explicit_deadline(text: str) -> dict[str, str] | None:
    """본문(지침·운영계획)에 라벨과 함께 적힌 마감일 → {date, label, text}.

    구간(`2026. 12. 1. ~ 12. 15.`)은 마감일로 보지 않는다 — 기간은 `_period` 칸이 맡는다.
    """
    for line in _lines(text):
        plain = _SPACES.sub(" ", _strip_bullet(line).replace("|", " ")).strip()
        if not plain or len(plain) > 140:
            continue
        if "~" in plain or "∼" in plain or "부터" in plain:
            continue
        if any(word in plain for word in _PERIOD_WORDS) and not _DEADLINE_WORD.search(plain):
            continue
        dates = list(_DATE.finditer(plain))
        if len(dates) != 1:
            continue
        if not _DEADLINE_WORD.search(plain) and not any(noun in plain for noun in _DEADLINE_NOUNS):
            continue
        parts = re.match(r"(20\d{2})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})", dates[0].group(0))
        if not parts:
            continue
        try:
            iso = f"{int(parts.group(1)):04d}-{int(parts.group(2)):02d}-{int(parts.group(3)):02d}"
        except ValueError:
            continue
        if not (2000 <= int(parts.group(1)) <= 2100):
            continue
        label = next((word for word in ("청구 마감", "제출 기한", "마감") if word.replace(" ", "") in plain.replace(" ", "")), "")
        if not label:
            label = next((f"{noun} 마감" for noun in _DEADLINE_NOUNS if noun in plain), "마감")
        return {"date": iso, "label": label, "text": plain[:120]}
    return None


def _target_sentences(text: str) -> list[str]:
    """`적용대상 기관은 …`처럼 조문 문장으로 적은 '누가'를 모은다 (내규·규칙).

    "다음과 같다"처럼 목록을 가리키는 말은 값이 아니다 — 그 경우는 라벨(`_after`)이 목록을 읽는다.
    """
    found: list[str] = []
    for line in _lines(text):
        for match in _TARGET_SENTENCE.finditer(line):
            value = _SENTENCE_TAIL.sub("", match.group("value")).strip(" :：-·")
            value = value.rstrip("으로").strip()
            if len(value) < 2 or _SENTENCE_EMPTY.match(value) or value in found:
                continue
            found.append(value)
    return found


def _after(text: str, labels: tuple[str, ...], *, max_items: int = 3, max_chars: int = 160) -> list[str]:
    """`적용 대상` 같은 라벨 뒤에 오는 항목 줄을 모은다 (라벨 줄 + 다음 불릿 줄들)."""
    lines = _lines(text)
    picked: list[str] = []
    for index, line in enumerate(lines):
        plain = _strip_bullet(line)
        bullets: list[str] = []
        numbers: list[str] = []
        if not any(plain.startswith(label) or f"{label}:" in plain for label in labels):
            continue
        # 같은 줄에 값이 있으면 그 값부터
        for label in labels:
            if f"{label}:" in plain:
                picked.append(plain.split(f"{label}:", 1)[1].strip())
                break
            if plain.startswith(label):
                tail = plain[len(label):]
                # 라벨 뒤에 곧바로 다른 글자가 붙으면 그 라벨이 아니다 — 보험 청구서류 표의
                # "대상포진진단비"가 "대상"으로 걸려 '누가' 칸이 "포진진단비"가 됐다(2026-12-06).
                # 붙어 올 수 있는 것은 구분자와 조사(은·는)뿐이다.
                if tail and not re.match(r"^(?:[\s:：\-–—·]|(?:은|는)(?=\s|$))", tail):
                    continue
                rest = tail.strip(" :：-·")
                # "적용대상은 교육공무직원" — 조사가 라벨에 붙어 오면 "은 …"이 값으로 남는다
                rest = re.sub(r"^(?:은|는)\s+", "", rest).strip(" :：-·")
                # 목차 줄("2. 적용 대상자 1")에서 라벨 일부만 걸리면 "자 1" 이 값으로 남는다 — 쪽번호 꼬리는 버린다
                # "적용대상은 다음과 같다"는 값이 아니라 목록을 가리키는 말이다 — 목록은 아래 불릿이 준다
                if rest and not _TOC_TAIL.match(rest) and len(rest) > 2 and not _SENTENCE_EMPTY.match(rest):
                    picked.append(rest)
                break
        for follower in lines[index + 1 : index + 1 + max_items * 2]:
            # 불릿(❍○•-※)으로 이어진 항목만 같은 목록으로 본다. "5. 적용 제외" 같은
            # 다음 절 제목에서 멈춰야 제외 대상을 "대상"으로 잘못 넣지 않는다.
            # ①~⑳ 로 적은 대상 목록도 같은 목록으로 본다(서울 지침: 대상자를 ①②③ 으로 적는다).
            numbered_line = bool(_NUMBERED.match(follower))
            if not re.match(r"^[○◦❍•·∙▶▷❏☞◇◆□■◈※*\-–—✔✓‣]\s*", follower) and not numbered_line:
                break
            item = _strip_bullet(follower)
            if numbered_line:
                item = _NUMBERED.sub("", item, count=1).strip(" :：-·")
            if 2 <= len(item) and "|" not in item:
                (numbers if numbered_line else bullets).append(item)
            if len(numbers) + len(bullets) >= max_items:
                break
        # ①②③ 로 적은 목록이 있으면 그것이 실제 대상이다 — 앞의 "다음 조건에 해당"은 머리말이다
        picked.extend(numbers or bullets)
        if picked:
            break
    out: list[str] = []
    for item in picked:
        item = _clean(item)[:max_chars]
        if item and "|" not in item and item not in out:
            out.append(item)
    return out[:max_items]


def _first_line(text: str, labels: tuple[str, ...], *, max_chars: int = 120) -> str:
    values = _after(text, labels, max_items=1, max_chars=max_chars)
    return values[0] if values else ""


# ── '얼마' 칸의 깨진 값 가드 ─────────────────────────────────
# 표 행을 칸 순서대로 옮겨 쓰면 숫자와 단위가 뒤집힌 조각이 된다.
#   2026-12-08 실제 카드: "급식비 월 만원15 월 만원16 원 인상10,000"
#     (원문 표: 급식비 | 월 15만원 | 월 16만원 | 인상 10,000원)
# 숫자·단위 모양이 아니면 '얼마' 칸에 쓰지 않고 "원문 확인"으로 대신하고, 목록 카드 금액 칸은 비운다.
_AMOUNT_TOKEN = re.compile(
    r"\d[\d,]*(?:\.\d+)?\s*(?:(?:억|조|천만|백만|만|천|백)\s*)*원"  # 5천만원 · 1억 5천만원 · 12,177원
    r"|\d[\d,]*(?:\.\d+)?\s*(?:점|개월|시간|일|%)"                    # 1,000점 · 월 20시간 · 휴가 5~25일
)
# 단위 뒤에 숫자가 바로 붙은 모양(`만원15`, `원 인상10,000`) — 표 칸이 뒤집힌 표식
_AMOUNT_BROKEN = re.compile(r"(?:만\s*원|천\s*원|억\s*원|원|점)\s*\d")
# 날짜 — 금액·일수가 아니다. "2026년 12월 9일"의 `일`을 일수로 읽어 '얼마' 칸에 날짜가 올라갔다(2026-12-10).
_DATE_LIKE = re.compile(r"(?:\d{4}\s*[.\-/년]\s*)?\d{1,2}\s*[.월]\s*\d{1,2}\s*일?")
AMOUNT_FALLBACK = "원문 확인"


def _has_figure(text: str) -> bool:
    """날짜를 걷어낸 뒤에도 금액·일수 토큰이 남는가."""
    return bool(_AMOUNT_TOKEN.search(_DATE_LIKE.sub(" ", text)))


def sane_amount(value: object) -> str:
    """'얼마' 칸에 쓸 수 있는 금액 문구인지 — 깨진 표 조각이거나 날짜뿐이면 빈 문자열."""
    text = _clean(value)
    if not text or len(text) > 120:
        return ""
    if _AMOUNT_BROKEN.search(text):
        return ""
    if not _has_figure(text):
        return ""
    return text


def display_amount(value: object) -> str:
    """화면에 쓸 '얼마' 값 — 깨졌으면 "원문 확인", 아예 없으면 빈 문자열(그 줄을 그리지 않는다)."""
    text = _clean(value)
    if not text:
        return ""
    return sane_amount(text) or AMOUNT_FALLBACK


def _figure(text: str) -> str:
    """금액·점수처럼 숫자가 있는 첫 문장 — '얼마' 칸.

    표 행(값 | 값)은 문장이 아니라 조각이라 먼저 거른다. 점수·지원금액을 직접 말한 줄을 우선한다.
    """
    candidates = [
        _strip_bullet(line)
        for line in _lines(text)
        if "|" not in line and 6 <= len(_strip_bullet(line)) <= 110
    ]
    # 휴가 지침은 금액이 아니라 **일수**가 '얼마' 칸의 값이다("재직기간 5년 이상 10년 미만 25일").
    # 2026-12-09: 일 단위를 빼 둔 탓에 장기재직·학습휴가 지침이 "원문 확인"으로만 나왔다.
    preferred = ("기본복지점수", "복지점수", "지원금액", "지원 한도", "지원한도", "지원 내용", "월 ", "부여일수", "휴가일수")
    figure = r"\d[\d,.]*\s*(?:점|원|만원|천원|일)"
    for line in candidates:
        if any(word in line for word in preferred) and re.search(figure, line) and _has_figure(line):
            return line[:100]
    for line in candidates:
        if re.search(figure, line) and _has_figure(line) and any(
            word in line for word in ("지원", "한도", "금액", "수당", "급여", "예산", "연가", "휴가", "일수")
        ):
            return line[:100]
    # 재직기간별 부여일수 표의 한 줄 — "5년 이상 10년 미만 : 5일" 처럼 금액 낱말이 없다
    for line in candidates:
        if re.search(figure, line) and _has_figure(line) and re.search(r"(?:재직\s*기간|근속|년\s*이상)", line):
            return line[:100]
    return ""


# 기간 라벨 + 구간 — 라벨부터 끝 날짜까지만 떼어 낸다.
#   예전에는 라벨이 있는 **줄 전체**(120자)를 '언제' 칸에 넣어서, 채용 공고 표 행이
#   "운전원 (공무원 결원대체) | 4명 | 2027. 1. 1.~2027. 12. 31.(1년, 기간제) | 방학중비근무 | … | 면접 심사"
#   처럼 통째로 화면에 올라갔다(2026-12-07 점검).
_PERIOD_RANGE = re.compile(
    r"(?P<label>공고\s*(?:및|와|과)?\s*접수\s*기간|접수\s*기간|신청\s*기간|모집\s*기간|응모\s*기간|공모\s*기간|"
    r"청구\s*기간|제출\s*기간|사용\s*기간|적용\s*기간|운영\s*기간)"
    r"\s*[:：|]?\s*"  # 라벨과 날짜 사이 — `:` `-` 와 표 칸 구분자(`접수기간 | 12. 9. ~ 12. 15.`)
    r"(?:\d{4}\s*[.\-/년]\s*)?\d{1,2}\s*[.\-/월]\s*\d{1,2}\.?\s*(?:\([^)]{0,12}\))?"
    r"(?:\s*\d{1,2}\s*[:시]\s*\d{0,2}\s*분?)?"
    r"\s*[~∼\-–～〜]\s*"
    r"(?:\d{4}\s*[.\-/년]\s*)?\d{1,2}\s*[.\-/월]\s*\d{1,2}\.?\s*(?:\([^)]{0,12}\))?"
    r"(?:\s*\d{1,2}\s*[:시]\s*\d{0,2}\s*분?)?"
    r"(?:\s*까지)?"
)
# 접수·신청 기간이 '언제' 칸의 답이다 — 운영·적용 기간은 그 다음
_PERIOD_PRIORITY = ("접수", "신청", "모집", "응모", "공모", "청구", "제출", "사용", "적용", "운영")


def _period(text: str) -> str:
    """적용·운영·신청·접수 기간 — '언제' 칸. 라벨이 붙은 구간만 떼어 낸다(표 행 덤프 금지)."""
    found: list[tuple[int, str]] = []
    for line in _lines(text):
        for match in _PERIOD_RANGE.finditer(line):
            label = _SPACES.sub("", match.group("label"))
            rank = next((i for i, word in enumerate(_PERIOD_PRIORITY) if word in label), len(_PERIOD_PRIORITY))
            # 표 칸 구분자(|)는 화면에 그대로 두지 않는다 — "접수기간 | 12. 9. ~ 12. 15." → "접수기간 12. 9. ~ 12. 15."
            value = _SPACES.sub(" ", match.group(0).replace("|", " ")).strip(" :：")
            found.append((rank, value))
    if found:
        found.sort(key=lambda row: row[0])
        return found[0][1][:120]
    # 라벨이 없어도 표 밖 한 줄에 두 날짜와 '~' 가 있으면 기간으로 본다(전각 물결표 ～·〜 포함, 2026-12-12).
    # 표 행(|)은 칸 조각이라 쓰지 않는다 — 칸 이름과 값이 섞여 문장이 되지 않는다.
    for line in _lines(text):
        plain = _strip_bullet(line)
        if "|" in plain:
            continue
        dates = _DATE.findall(plain)
        if 2 <= len(dates) and any(tilde in plain for tilde in ("~", "∼", "～", "〜")) and len(plain) <= 120:
            return plain[:120]
    return ""


# 채용 공고의 면접·전형 일정 줄 — 자격(누가)이 아니라 일정이다.
#   "1차 서류심사 합격자", "일시: 2026. 12. 11.(금) 면접 시간 조정", "준비 사항: 수업 시연" 이
#   '누가'와 '나도 받을 수 있을까'에 들어가 신청 자격처럼 읽혔다(2026-12-07 점검).
_SCHEDULE_START = (
    "일시", "시간", "장소", "준비 사항", "준비사항", "전형", "면접", "시험", "서류심사", "서류 심사",
    "실기", "심사", "발표", "합격자", "접수기간", "접수 기간", "계약기간", "계약 기간", "근무기간", "근무 기간",
)
_SCHEDULE_WORD = re.compile(r"면접|서류\s*심사|실기\s*심사|전형\s*(?:일정|시간|장소)|시험\s*(?:일정|시간|장소)|합격자\s*발표")


def _is_schedule(value: str) -> bool:
    """이 항목이 자격이 아니라 면접·전형 일정인가."""
    plain = _clean(value)
    if not plain:
        return False
    if plain.startswith(_SCHEDULE_START):
        return True
    return bool(_SCHEDULE_WORD.search(plain))


def _checklist(targets: list[str]) -> list[str]:
    """대상 문장을 그대로 확인 목록으로. 화면이 '모두 해당하면' 문장을 붙여 준다."""
    out: list[str] = []
    for target in targets:
        item = target.strip(" .·")
        if not item or len(item) > 110:
            item = item[:110].rsplit(" ", 1)[0]
        if item and item not in out:
            out.append(item)
    return out[:5]


def _summary_lines(text: str, *, limit: int = 3) -> list[str]:
    """요약에 쓸 문장 — 목차 점선·사례 문장·"붙임과 같이 안내" 같은 공허한 줄은 뺀다.

    2026-12-05 점검: 교원모아 공개 25건 중 14건의 카드 요약이 "…을 붙임과 같이 안내드립니다"
    였고, 지침 PDF 는 목차 앞 3줄(점선 줄)이 그대로 요약이 됐다.
    """
    out: list[str] = []
    for line in _lines(text):
        plain = _strip_bullet(line)
        if not (20 <= len(plain) <= 160) or "|" in plain:
            continue
        if _TOC_LINE.search(plain) or _EXAMPLE_LINE.match(plain):
            continue
        if _HOLLOW_SUMMARY.search(plain) and len(plain) < 80:
            continue
        if not _SUMMARY_END.search(plain):
            continue
        if plain in out:
            continue
        out.append(plain)
        if len(out) >= limit:
            break
    return out


def _documents(text: str) -> list[str]:
    items = _after(text, ("제출서류", "구비서류", "첨부서류", "신청서류", "제출 서류"), max_items=8, max_chars=80)
    # 목차 점선·쪽번호 꼬리가 서류 이름으로 남지 않게 (`붙임 1. 신청서 ········· 15`)
    items = [re.sub(r"\s*[·ㆍ.]{3,}\s*\d*\s*$", "", item).strip() for item in items]
    items = [item for item in items if item and not _TOC_LINE.search(item) and not _HOLLOW_SUMMARY.search(item)]
    if items:
        return items
    # 서식 이름만 따로 적힌 경우 (붙임1, 서식2 …)
    out: list[str] = []
    for line in _lines(text):
        plain = _strip_bullet(line)
        plain = re.sub(r"\s*[·ㆍ.]{3,}\s*\d*\s*$", "", plain).strip()
        if not plain or _TOC_LINE.search(plain) or _HOLLOW_SUMMARY.search(plain):
            continue
        if re.match(r"^\[?\s*(?:붙임|서식)\s*\d*\]?\s*[.:]?\s*\S", plain) and len(plain) <= 90:
            out.append(plain)
        if len(out) >= 6:
            break
    return out


def _mistakes(text: str) -> list[str]:
    """'자주 막히는 함정' 칸 — 기한·이월·환수·중복·미사용·불인정·감액·증빙 누락만.

    낱말 하나('제외'·'반드시')로 조문·정의·목차를 끌어오던 규칙을 문장 모양까지 보게 바꿨다.
    2026-12-02 실제 수집분: 충북 「단체협약 해설」·교육부 가이드라인·경기 복무안내의
    "임금은 근속수당을 제외한 통상임금으로 지급한다."·"(적용 예외) … 적용 제외"·"문 1. …" 같은
    조문·정의·질문 문장이 함정 칸에 올라 화면에 그대로 보였다.
    """
    picked: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    for index, line in enumerate(_lines(text)):
        plain = _strip_bullet(line)
        if not _is_pitfall(plain):
            continue
        # 같은 문장이 표·본문에 두 번 적힌 경우(각사 분담 보상건 …) — 띄어쓰기만 다른 중복은 하나로
        key = re.sub(r"[\s.,·…]+", "", plain)
        if key in seen:
            continue
        seen.add(key)
        picked.append((-_pitfall_rank(plain), index, plain[:160]))
    picked.sort(key=lambda row: (row[0], row[1]))
    return [plain for _, _, plain in picked[:4]]


def _pitfall_body(plain: str) -> str:
    """꼬리 괄호·꺾쇠는 설명이라 본문에서 뺀다 — '초과할 수 없음(휴게시간 제외)' 의 '제외' 로 함정이 되지 않게."""
    body = re.sub(r"\s*\([^()]*\)\s*$", "", plain).strip()
    return re.sub(r"\s*<[^<>]*>\s*$", "", body).strip()


def _is_pitfall(plain: str) -> bool:
    """이 줄이 '놓치면 손해'인 문장인가 — 조문·정의·목차·질문·표 조각은 아니다."""
    if len(plain) < 10 or len(plain) > 120 or "|" in plain:
        return False
    # 사례·예시로 든 문장("09:10분 출근 : 유연근무 신청 불가")은 함정이 아니다 — 교직원이 놓치는 규칙만 남긴다
    if _EXAMPLE_LINE.match(plain):
        return False
    label = _PITFALL_LABEL.match(plain)
    if label and _DEADLINE.search(label.group(1)):
        return True
    if _TOC_LINE.search(plain):
        return False
    if _QA_LINE.match(plain) or plain.rstrip().endswith(("?", "？")):
        return False
    if _STATUTE_HINT.search(plain) or _PITFALL_DEF.search(plain) or _RULE_SUBJECT.match(plain):
        return False
    if _FRAGMENT_START.match(plain):
        return False
    body = _pitfall_body(plain)
    if _PITFALL_SOFT.search(body):
        return False
    if not _PITFALL_END.search(body):
        return False
    if not _PITFALL_CUES.search(body):
        return False
    return not _PITFALL_PROTECT.search(body)


def _pitfall_rank(plain: str) -> int:
    """화면 위쪽에 둘 함정 — 기한이 먼저, 그다음 이월·환수·미사용."""
    if _DEADLINE.search(plain):
        return 3
    if _EXPIRY.search(plain):
        return 2
    return 1


def _contact(text: str) -> str:
    """문의처 — 목차 문장이 아니라 전화번호·부서가 붙은 줄만."""
    for line in _lines(text):
        plain = _strip_bullet(line)
        if len(plain) > 110 or "|" in plain:
            continue
        if not any(word in plain for word in ("문의처", "문의", "담당부서", "담당자", "연락처")):
            continue
        if re.search(r"\d{2,4}\s*[-)]\s*\d{3,4}|☎|콜센터|1588|1600|\d{4}-\d{4}", plain):
            return plain
    return ""


def _forms(attachments: list[dict[str, str]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in attachments:
        name = _clean(item.get("name"))
        url = _clean(item.get("url"))
        if not name or not url.startswith("https://"):
            continue
        if not name.lower().endswith(_FORM_EXT):
            continue
        stem = re.sub(r"\.(hwp|hwpx|hml|pdf|docx?|xlsx?|zip|alz)$", "", name, flags=re.I)
        if stem.strip(" ._-") in _PLACEHOLDER:
            continue
        if name in seen:
            continue
        seen.add(name)
        out.append({"name": name, "url": url})
        if len(out) >= 8:
            break
    return out


@dataclass(frozen=True)
class RefineRules:
    """운영자 규칙(edu_refine_rules.body)에서 코드가 읽는 스위치.

    본문 전체는 AI 2차 가공의 지침이다. 코드는 `- 키: 값` 줄만 읽는다 — 모르는 줄은 무시한다.
    """

    version: str = "default"
    plain_titles: bool = True
    pitfall_max: int = 4
    headline_max: int = 120


_RULE_LINE = re.compile(r"^\s*[-*]\s*(?P<key>[a-z_]+)\s*[:=]\s*(?P<value>[^\n#]+)$", re.M)


def parse_rules(body: str | None, *, version: str = "") -> RefineRules:
    """규칙 본문 → 스위치. 없거나 이상하면 기본값."""
    values: dict[str, str] = {}
    for match in _RULE_LINE.finditer(body or ""):
        values[match.group("key").strip()] = match.group("value").strip()
    def _bool(key: str, default: bool) -> bool:
        raw = values.get(key, "").lower()
        if raw in ("false", "0", "no", "off", "아니오"):
            return False
        if raw in ("true", "1", "yes", "on", "예"):
            return True
        return default
    def _int(key: str, default: int, low: int, high: int) -> int:
        try:
            return max(low, min(high, int(values[key])))
        except (KeyError, ValueError):
            return default
    return RefineRules(
        version=version or values.get("version") or "default",
        plain_titles=_bool("plain_titles", True),
        pitfall_max=_int("pitfall_max", 4, 1, MISTAKES_CAP),
        headline_max=_int("headline_max", 120, 40, 200),
    )


MISTAKES_CAP = 10


def build_guide(
    program: dict[str, Any],
    *,
    generated_at: dt.datetime | None = None,
    rules: "RefineRules | None" = None,
) -> dict[str, Any]:
    """글 하나(dict) → 2차 가공 결과(guide). 순수 함수 — 네트워크·키 없이 돈다.

    첨부 본문은 앞 RULE_CHARS(8,000자)만 본다 — 전문을 저장하기 전과 같은 초안을 낸다. 전문은 AI 가 읽는다.
    """
    text = rule_text(program.get("attachment_text")).strip()
    body = "\n".join(filter(None, [str(program.get("summary") or ""), text]))
    rules = rules or RefineRules()
    name = _clean(program.get("name"))
    # 글 유형과 지침에 적힌 마감일 — 공개 기준(quality)과 화면(기간 칸·검색 제목)이 같이 쓴다
    kind = doc_kind(name, body)
    deadline = _explicit_deadline(text)
    org = _clean(program.get("provider") or program.get("agency") or "")
    url = _clean(program.get("url") or "")

    # 라벨은 지침마다 띄어쓰기가 다르다 — "적용 대상"도 "적용대상"도 같은 라벨이다
    # (부산 학습휴가·장기재직휴가 지침은 "□ 적용대상"으로 적혀 있어 '누가' 칸이 비었다, 2026-12-04)
    found_targets = _after(body, TARGET_LABELS, max_items=4, max_chars=110) or _target_sentences(body)
    # 면접·전형 일정은 자격이 아니다 — '누가'에서 빼서 별도 칸(quick.schedule)으로 보낸다
    targets = [item for item in found_targets if not _is_schedule(item)]
    schedule_items = [item for item in found_targets if _is_schedule(item)]
    figure = _figure(text)
    period = _period(text) or _clean(program.get("deadline") or program.get("apply_end") or "")
    contact = _contact(text)
    documents = _documents(text)
    mistakes = _mistakes(text)[: rules.pitfall_max]
    forms = _forms(list(program.get("attachments") or []))
    practice = build_practice(program)

    quick: dict[str, str] = {}
    if targets:
        quick["who"] = plaintext.plainify(targets[0])[:100]
    if figure:
        # 표 칸이 뒤집혀 숫자·단위가 깨진 값은 그대로 올리지 않는다 (2026-12-08)
        quick["amount"] = display_amount(plaintext.plainify(figure))
    if period:
        quick["when"] = plaintext.plainify(period)
    if org:
        quick["where"] = f"{org} 홈페이지"
    if schedule_items:
        # "일시: … · 준비 사항: …" — 화면은 이 값을 '전형 일정' 줄로 따로 보여 준다
        quick["schedule"] = plaintext.plainify(" · ".join(schedule_items))[:200]

    faq: list[dict[str, str]] = []
    if period:
        faq.append({"q": "언제까지 신청하나요?", "a": period})
    if documents:
        faq.append({"q": "무엇을 준비해야 하나요?", "a": " · ".join(documents[:4])})
    if contact:
        faq.append({"q": "어디에 문의하나요?", "a": contact})
    if program.get("amount") and not figure:
        faq.append({"q": "얼마나 지원되나요?", "a": _clean(program.get("amount"))})

    # 제목·요약·핵심 값의 공문투를 걷어낸다 — "1점은 1천원에 상당하는 것으로 봄" 같은 문장이 화면에 남지 않게
    plain_name = plaintext.plain_title(name) if rules.plain_titles else name
    headline = plain_name[:80]
    if figure:
        headline = f"{headline} — {plaintext.plainify(figure)[:60]}"
    headline = headline[: rules.headline_max]

    summary_lines = _summary_lines(text)

    guide: dict[str, Any] = {
        "version": GUIDE_VERSION,
        "generated_at": (generated_at or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="seconds"),
        "headline": headline,
        "title_raw": name if name != plain_name else "",
        "rules_version": rules.version,
        "doc_type": kind,
        "quick": quick,
        "checklist": _checklist(targets),
        "checklistMode": "all" if _checklist(targets) else "all",
        "documents": documents,
        "mistakes": mistakes,
        "faq": faq,
        "forms": forms,
        "sources": ([{"label": f"{org} 원문" if org else "원문", "url": url}] if url.startswith("https://") else []),
        "attachment_summary": plaintext.plain_summary(summary_lines, max_chars=400),
        # 화면 보조용 원문 발췌(파일명·목차·쪽번호를 걷어낸 1,200~1,500자). 본문이 첨부 덤프였던
        # 옛 글은 이 발췌를 <details> 로 접어 둔다 — 목차 앞 3줄을 그대로 펼쳐 놓지 않는다(2026-12-05)
        **({"attachment_excerpt": excerpt} if (excerpt := plaintext.display_text(text, limit=1400)) and len(excerpt) >= 80 else {}),
        "contact": contact,
        "target_raw": targets,
    }
    if practice:
        guide["practice"] = practice
    if deadline:
        guide["deadline"] = deadline
    # 자료형·서식형에 실무 절차가 없으면 빈 절차 칸을 만들지 않고 "원문 핵심 요약" 모드로 보여 준다
    # (화면 lib/program-guide.ts 의 summaryMode — 첨부에서 읽은 내용이 본문 역할을 한다)
    practice_shown = bool(practice) and practice.get("confidence") in ("high", "low") and bool(
        practice.get("steps") or practice.get("approvalNote")
    )
    if kind in (DOC_MATERIAL, DOC_FORM) and not practice_shown:
        guide["summary_mode"] = "source"
    # 빈 칸은 싣지 않는다 — 화면이 "없음"을 그리지 않게
    for key in ("checklist", "documents", "mistakes", "faq", "forms", "sources"):
        if not guide.get(key):
            guide.pop(key, None)
    if not quick:
        guide.pop("quick", None)
    if not _checklist(targets):
        guide.pop("checklistMode", None)
    # 공개 여부 판정 — 공고문을 읽고 만든 해설인지 여기서 한 번 본다(apply 단계가 이 값을 보고 거른다)
    return quality.annotate(guide, attachment_chars=len(text))


def schedule_conflict(
    board_start: object,
    board_end: object,
    attachment_text: object,
    *,
    posted_at: object = None,
) -> dict[str, Any] | None:
    """게시판 접수기간과 첨부 공고문 접수기간이 다르면 **그 사실만** 남긴다 (2026-12-30).

    pen_job:1188031 — 게시판 "3. 접수 기간: 2026. 12. 29.(화) ~ 12.31.(목) 17:00 까지",
    첨부 공고문 "가. 접수 기간: 2026. 12. 21.(월)". 해설이 두 기간을 나란히 적고 "학교에 확인했나요?"
    까지 넣었지만, 그 문장은 AI 해설이 읽어 낼 때만 생겼다 — 자동 플래그가 없으면 다음 같은 글도
    잡히지 않는다. 그래서 규칙 기반 가공에서 한 번 판정해 extra.schedule_conflict 에 남긴다.

    값을 바꾸지 않는다(게시판 기간을 그대로 둔다). 가까운 날짜(14일 안)의 오차는 pipeline 이 이미
    공고문 우선으로 고치고 extra.date_conflict 에 남기므로, 그때는 이 플래그를 만들지 않는다 —
    같은 사실을 두 번 적으면 어느 쪽이 진짜인지 읽기 어려워진다.

    다만 게시판 날짜가 **연도 오타**(‘2026-01-04’ ← ‘2027-01-04’, pen_job:1188313)면
    chosen='attachment' · year_typo=[…] 로 알려 pipeline 이 그 필드만 첨부 날짜로 고친다(2027-01-01).
    """
    from . import normalize  # 순환 임포트를 피해 함수 안에서

    start, end = normalize.parse_application_period(attachment_text, posted_at=posted_at)
    if not start and not end:
        # 구간(~)이 아니라 "가. 접수 기간: 2026. 12. 21.(월)" 처럼 한 날짜만 적은 공고문 — 라벨 줄에서 읽는다
        start = _labeled_period_date(attachment_text)
    board = {"start": normalize.ymd(board_start), "end": normalize.ymd(board_end)}
    attachment = {"start": start, "end": end}
    # 한쪽에 기간이 아예 없으면 비교할 것이 없다 — 첨부에서 채운 글은 충돌이 아니다
    if not (board["start"] or board["end"]) or not (attachment["start"] or attachment["end"]):
        return None

    def _year_typo(board_value: str | None, attachment_value: str | None) -> bool:
        """게시판 날짜가 연도 오타인가 — 그럼면 첨부 공고문 날짜를 쓴다.

        2027-01-01 pen_job:1188313: 게시판 목록 필드 `2026-01-04` · 본문·첨부 `2027. 1. 4.(월)`.
        게시판 날짜가 게시일보다 이미 지난 해이고, 첨부 날짜가 같은 월·일의 다음 해거나
        게시일 이후의 그럴듯한 날짜(게시일보다 300일 넘게 과거인 게시판 날짜)일 때 오타로 본다.
        """
        if not board_value or not attachment_value:
            return False
        try:
            b = dt.date.fromisoformat(str(board_value)[:10])
            a = dt.date.fromisoformat(str(attachment_value)[:10])
            ref = dt.date.fromisoformat(str(posted_at)[:10]) if posted_at else dt.date.today()
        except ValueError:
            return False
        if a < ref - dt.timedelta(days=7):
            return False
        # ① 같은 월·일인데 해만 다르다 — 1년 오타의 가장 흔한 꼴
        if b.strftime("%m-%d") == a.strftime("%m-%d") and a.year != b.year and b < ref:
            return True
        # ② 게시판 날짜가 게시일보다 1년 가까이 과거 — 지난 해 날짜를 그대로 쓴 것
        return (ref - b).days >= 300

    fields = [
        field
        for field in ("start", "end")
        if board[field] and attachment[field] and board[field] != attachment[field]
    ]
    if not fields:
        return None
    year_typo = [field for field in fields if _year_typo(board[field], attachment[field])]
    return {
        "board": board,
        "attachment": attachment,
        "fields": fields,
        # 어느 쪽을 화면 값으로 쓸지 — 보통은 게시판 값을 그대로 두고, 연도 오타 필드만 첨부를 쓴다
        "chosen": "attachment" if year_typo else "board",
        **({"year_typo": year_typo} if year_typo else {}),
    }


# "가. 접수 기간: 2026. 12. 21.(월)" — 접수·신청 라벨이 붙은 줄
_APPLY_LABEL_LINE = re.compile(r"(?:접수|신청|원서|응시원서|제출)\s*기간")


def _labeled_period_date(text: object) -> str | None:
    """접수·신청 기간 라벨 줄에서 첫 날짜 — 구간 표기가 아닌 한 날짜 공고문용."""
    from . import normalize

    lines = [line for line in str(text or "").splitlines()]
    for index, line in enumerate(lines):
        if not _APPLY_LABEL_LINE.search(line):
            continue
        following = lines[index + 1] if index + 1 < len(lines) else ""
        for candidate in (line, following):
            value = normalize.ymd(candidate)
            if value:
                return value
    return None


def columns_from_guide(guide: dict[str, Any]) -> dict[str, Any]:
    """guide → programs 의 개별 컬럼(2차 가공 반영용)."""
    quick_amount = (guide.get("quick") or {}).get("amount", "")
    return {
        "attachment_summary": guide.get("attachment_summary", ""),
        # 목록 카드에 큰 글씨로 나가는 값 — 깨진 금액은 비운다("원문 확인"은 상세의 '얼마' 칸에서만)
        "amount": sane_amount(quick_amount),
        "target": (guide.get("quick") or {}).get("who", ""),
        "documents": list(guide.get("documents") or []),
        "pitfalls": list(guide.get("mistakes") or []),
        "guide": guide,
    }


# ── 실무 체크포인트(guide.practice) ─────────────────────────
# 교직원이 막히는 지점은 내용이 아니라 절차다. 원문 첨부에 적힌 것만 뽑는다 — 없는 절차·메뉴 경로를 만들지 않는다.
# 재료는 enrich.practice_slice 가 만든 practice_text(절차 표시 주변)이고, 없으면 attachment_text 로 내려간다.

_PRACTICE_LABELS = (
    "추진절차", "처리절차", "신청절차", "업무절차", "처리흐름", "신청 및 승인", "신청·승인",
    "검토 및 승인", "지급 절차", "청구 절차", "처리 단계", "업무 처리 절차",
)
_FORM_NO = re.compile(r"(붙임\s*\d+(?:-\d+)?|서식\s*\d+|별지\s*제?\s*\d+\s*호?\s*서식)")
_SYSTEM_IN_LINE = re.compile(r"(NEIS|나이스|K-에듀파인|에듀파인|업무포털|복지포털)")
_SYSTEM_PATH = re.compile(r"(NEIS|나이스|K-에듀파인|에듀파인|업무포털|복지포털)\s*[>＞›]\s*([^|]{2,60})")
# 절차·함정이 아닌 줄을 걸러 내는 표식 — ①~⑳ 은 절차 번호로도 쓰이지만 법령 조문 번호로도 쓰인다.
# 2026-12-02 실제 수집분: 부산 「장기재직휴가 운영지침」·충북 「단체협약 해설」의 ①②③ 은
# 절차가 아니라 「지방공무원 복무규정」·협약 조문이라, 그대로 단계로 올리면 화면에
# "1. 공무원의 재직기간은 …" 같은 법 조문이 '이 순서로 하세요' 로 보인다.
# (_STATUTE_HINT 자체는 위 함정 판정에서 정의한다 — 실무 절차와 함정이 같은 기준을 쓴다)
# 단계로 볼 수 있는 낱말 — 신청·결재·제출처럼 '무엇을 하는지'가 있는 줄만 남긴다
_ACTION_WORDS = (
    "신청", "작성", "제출", "결재", "승인", "확인", "청구", "등록", "입력", "완료",
    "처리", "발급", "지급", "신고", "상신", "통보", "요청", "배정", "점검", "안내",
    "접수", "지출", "정산", "변경", "취소", "해제", "전송", "다운로드", "업로드", "출력",
)
# 목차·절 제목만 있는 줄
_HEADING_ONLY = {
    "정의", "의의", "목적", "목 차", "판단원칙", "판례 입장", "적용대상", "적용 대상",
    "운영원칙", "기본방침", "세부내용", "행정사항", "추진근거", "신청 및 승인", "취소·해제",
}
_SENTENCE_END = re.compile(r"(?:한다|된다|있다|없다|따른다|아니한다|말한다|정한다|규정한다)\s*[.。]?$")
# 일정표 행 — "9.17.", "2027.1월", "12.14.~12.21." 처럼 날짜로 시작하는 칸
_SCHEDULE_DATE = re.compile(r"\d{1,2}\s*월|\d{1,2}\s*\.\s*\d{1,2}\s*(?:[.~\-]|월)|\d{4}\s*\.\s*\d{1,2}")
_FLOW = re.compile(r"[⇩⬇↓]")
_NUMBERED = re.compile(r"[\u2460-\u2473]")
_SEED_PATH = Path(__file__).resolve().parents[2] / "data" / "practice_seed.json"
_seed_cache: dict[str, Any] | None = None


def load_practice_seed(path: str | Path | None = None) -> dict[str, Any]:
    """사람이 확인한 실무 절차 시드(pipeline/data/practice_seed.json).

    파일이 없거나 깨져도 파이프라인은 규칙 추출로 계속 돈다 — 시드는 덮어쓰기일 뿐 필수가 아니다.
    """
    global _seed_cache
    if path is None and _seed_cache is not None:
        return _seed_cache
    target = Path(path) if path else _SEED_PATH
    if not target.exists():
        data: dict[str, Any] = {"version": 1, "items": []}
    else:
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {"version": 1, "items": []}
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        data = {"version": 1, "items": []}
    if path is None:
        _seed_cache = data
    return data


def _seed_for(program: dict[str, Any], seed: dict[str, Any] | None) -> dict[str, Any] | None:
    """`source:source_id` 가 맞거나 제목 정규식이 맞는 시드 하나. 값이 있으면 규칙 결과를 덮어쓴다."""
    items = (seed or {}).get("items") or []
    ident = f"{program.get('source') or ''}:{program.get('source_id') or ''}"
    title = _clean(program.get("name"))
    for item in items:
        if not isinstance(item, dict):
            continue
        match = item.get("match") or {}
        if isinstance(match, dict) and match.get("id") and match.get("id") == ident:
            return _normalize_practice(item.get("practice"))
        pattern = match.get("title_regex") if isinstance(match, dict) else None
        if isinstance(pattern, str) and pattern and title:
            try:
                if re.search(pattern, title):
                    return _normalize_practice(item.get("practice"))
            except re.error:
                continue
    return None


def _normalize_practice(raw: object) -> dict[str, Any] | None:
    """시드·규칙 결과를 guide.practice 모양으로 맞춘다 (웹 lib/practice.ts 와 같은 키)."""
    if not isinstance(raw, dict):
        return None
    confidence = raw.get("confidence")
    if confidence not in ("high", "low", "none"):
        confidence = "low"
    steps: list[dict[str, Any]] = []
    for index, step in enumerate(raw.get("steps") or []):
        if not isinstance(step, dict):
            continue
        action = _clean(step.get("action"))[:120]
        if not action:
            continue
        number = step.get("n")
        steps.append({
            "n": number if isinstance(number, int) and number > 0 else index + 1,
            "actor": _clean(step.get("actor"))[:20],
            "action": action,
            "system": _clean(step.get("system"))[:20],
            "note": _clean(step.get("note"))[:200],
        })
    return {
        "version": PRACTICE_VERSION,
        "approvalPath": raw.get("approvalPath") if raw.get("approvalPath") in ("school", "office", "system", "mixed", "unknown") else "unknown",
        "approvalNote": _clean(raw.get("approvalNote"))[:200],
        "steps": steps[:8],
        "docs": [
            {
                "name": _clean(doc.get("name"))[:80],
                "form": _clean(doc.get("form"))[:20],
                "when": _clean(doc.get("when"))[:12],
            }
            for doc in (raw.get("docs") or [])
            if isinstance(doc, dict) and _clean(doc.get("name"))
        ][:PRACTICE_DOCS_MAX],
        "season": raw.get("season") if isinstance(raw.get("season"), dict) else None,
        "neis": [
            {"system": _clean(row.get("system"))[:20], "path": _clean(row.get("path"))[:80], "note": _clean(row.get("note"))[:200]}
            for row in (raw.get("neis") or [])
            if isinstance(row, dict) and _clean(row.get("system")) and (_clean(row.get("path")) or _clean(row.get("note")))
        ][:3],
        "basis": [
            {"quote": _clean(b.get("quote"))[:200], "from": _clean(b.get("from"))[:80]}
            for b in (raw.get("basis") or [])
            if isinstance(b, dict) and _clean(b.get("quote"))
        ][:3],
        "confidence": confidence,
    } if (steps or raw.get("approvalNote") or raw.get("docs") or raw.get("season") or raw.get("neis")) else None


def _is_action_step(candidate: str, *, sentences: bool = False) -> bool:
    """이 줄이 '교직원이 하는 일'인가 — 법령 조문·목차 낱말·대상 목록은 단계가 아니다.

    `sentences=True` 는 `Ⅲ. 신청 및 승인` 처럼 절차라고 밝힌 목차 아래를 볼 때다. 그 안의
    "‣ 신청서를 작성해 학교장에게 제출한다." 는 서술형이지만 절차다 — 길이만으로 버리지 않는다.
    """
    plain = candidate.strip()
    if len(plain) < 3:
        return False
    # 표·PDF 에서 셀이 여러 줄로 붙어 온 조각(`경력증명서 발급\n전`)·제어문자(\x00)·목차 번호(`07 개인실손…`)는
    # 단계가 아니라 추출 부스러기다 — 화면에 그대로 올리면 글이 깨져 보인다(2026-12-06)
    if "\n" in plain or any(ord(char) < 32 for char in plain):
        return False
    if re.match(r"^0\d\s", plain):
        return False
    if plain in _HEADING_ONLY:
        return False
    if _STATUTE_HINT.search(plain):
        return False
    # 조문·설명 문장은 길고 서술형으로 끝난다("…할 수 있다."). 짧은 단계 문구는 통과시킨다.
    if not sentences and len(plain) > 24 and _SENTENCE_END.search(plain):
        return False
    # "…신청한 경우 예비후보자 등록을 위해" 같은 조건절은 조문 설명이지 단계가 아니다
    if "경우" in plain and len(plain) > 30:
        return False
    return any(word in plain for word in _ACTION_WORDS)


def _looks_like_schedule(steps: list[str]) -> bool:
    """이 목록이 절차가 아니라 **일정표**인가.

    전보·채용 시행계획은 "9.17. 노사협력과 확정 알림 / 9.18. 학교" 처럼 날짜와 부서만 있는 표를 쓴다.
    이 표를 단계로 올리면 화면에 "1. 9.18. 학교" 가 *이 순서로 하세요* 로 보인다(2026-12-03 경남 전보시행 확인).
    날짜가 붙은 줄이 절반 이상이면 절차가 아니라 일정표로 본다.
    """
    if len(steps) < 3:
        return False
    dated = sum(1 for step in steps if _SCHEDULE_DATE.search(step))
    return dated * 2 >= len(steps)


def _flow_ok(flow: list[tuple[str, str]]) -> bool:
    """두 칸짜리 흐름은 결재·승인·제출이 있을 때만 단계로 본다.

    급여 매뉴얼의 경력증명서 서식 흐름처럼 ⇨ 두 칸이 우연히 붙은 것을
    "1. 경력증명서 발급 전 / 2. 경력증명서 제출 교육공무직원" 으로 올리지 않게(2026-12-06).
    """
    if len(flow) >= 3:
        return True
    short = [action for action, _ in flow if len(action) <= 8]
    return len(flow) == 2 and any(
        any(word in action for word in ("결재", "승인", "제출", "신청")) for action in short
    )


def _numbered_steps(text: str, *, min_ratio: float = 0.0) -> list[str]:
    """①~⑳ 으로 시작하는 절차 — 표 행이 `|` 로 붙어 와도 ① 기준으로 쪼갠다.

    `min_ratio` 는 '이 묶음이 절차 목록인가' 판정이다. ①~⑳ 은 절차 번호로도 조문 번호로도 쓰여서,
    걸러 낸 줄이 절반도 안 되면 그 묶음은 절차가 아니라 조문·목록으로 보고 통째로 버린다
    (충북 「단체협약 해설」 ①②③ 은 협약 조문이라 2/8 만 단계처럼 보였다).
    """
    marks = list(_NUMBERED.finditer(text or ""))
    seen: list[str] = []
    out: list[str] = []
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else min(len(text), mark.start() + 120)
        chunk = text[mark.start():end].split("\n", 1)[0]
        chunk = chunk.replace("|", " ").replace("⇨", " ").replace("→", " ")
        chunk = _SPACES.sub(" ", chunk).strip()
        chunk = _NUMBERED.sub("", chunk, count=1).strip(" :·-")
        if not (2 <= len(chunk) <= 100) or chunk in seen:
            continue
        seen.append(chunk)
        if _is_action_step(chunk):
            out.append(chunk)
    if min_ratio and seen and (len(out) / len(seen)) < min_ratio:
        return []
    return out


def _flow_steps(text: str) -> list[tuple[str, str]]:
    """`⇩` 로 이어지는 결재·처리 흐름 — (단계, 비고) 목록.

    교육청 지침의 절차 표는 `… ⇩ 결재 [ ☞ 재직기간 등 나이스 확인 후 결재 ⇩ 휴가실시 …` 처럼
    ⇩ 뒤에 단계 이름이 온다. ①~⑳ 이 법령 조문에 쓰인 문서에서도 이 흐름은 절차라서 먼저 본다.
    """
    parts = _FLOW.split(text or "")
    if len(parts) < 3:  # 머리말 + 단계 2개 미만이면 흐름이 아니다
        return []
    out: list[tuple[str, str]] = []
    for raw in parts[1:]:
        chunk = _SPACES.sub(" ", raw.replace("|", " ")).strip()
        # 줄바꿈은 공백으로 — PDF 표의 여러 줄 셀이 "경력증명서 발급\n전" 처럼 단계로 올라오지 않게
        chunk = re.sub(r"\s*\n\s*", " ", chunk)
        if not chunk:
            continue
        head, _, tail = chunk.partition("☞")
        action = re.split(r"\s*[\[(]\s*", head.strip())[0].strip(" :·-…")
        note = _SPACES.sub(" ", tail).strip(" :·-…")[:200] if tail else ""
        if 2 <= len(action) <= 60 and action not in [step for step, _ in out]:
            out.append((action, note))
    return out[:8]


def _label_steps(text: str) -> list[str]:
    """`추진절차:` 같은 라벨 뒤 줄들 — 라벨이 없으면 빈 목록(추측하지 않는다)."""
    lines = _lines(text)
    for index, line in enumerate(lines):
        plain = _strip_bullet(line)
        label = next((lab for lab in _PRACTICE_LABELS if plain.startswith(lab) or f"{lab}:" in plain), "")
        if not label:
            continue
        out: list[str] = []
        head = plain.split(label, 1)[1].strip(" :：-·")
        if 4 <= len(head) <= 100:
            out.append(head)
        for follower in lines[index + 1 : index + 7]:
            item = _strip_bullet(follower).replace("|", " ").strip()
            if not item or len(item) > 100:
                continue
            out.append(item)
        return out[:6]
    return []


# ── 절차 제목 아래 불릿 묶음 ────────────────────────────────
# `신청 및 승인`·`청구 절차` 처럼 절차라고 밝힌 제목 바로 아래의 ○·‣ 줄이 실제 절차다.
# 예전에는 ①~⑳ 이 보이면 문서 어느 구간이든 번호를 모아, 단체협약 해설·변경사항 목록이
# '1. … 하세요' 로 나왔다(2026-12-06 goegn 1358668·cbe 1581361).
_PROC_HEAD = (
    "추진절차", "처리절차", "신청절차", "업무절차", "업무처리 절차", "업무 처리 절차",
    "처리흐름", "신청 및 승인", "검토 및 승인", "신청 및 배정", "지급 절차", "지급절차",
    "청구 절차", "청구절차", "처리 단계", "추진 절차",
)
# 제목 줄 끝의 쪽번호(`Ⅸ. 업무 처리 서식 35`) — 목차 줄이다
_PAGE_NO_TAIL = re.compile(r"\s\d{1,3}\s*$")
_TOC_LIKE = re.compile(r"[·．.\u2026]{4,}")
# 절차 제목이 아닌 것 — 목차·서식 안내·변경사항 요약은 `청구 절차` 같은 제목이 아니다
_NOT_PROC_HEAD = ("서식", "목차", "목 차", "차례", "변경 사항", "변경사항", "주요 변경", "개정 사항")


def _procedure_block(text: str) -> list[str]:
    """절차 제목 + 그 아래 불릿 줄들을 단계로 — 가장 알찬 묶음 하나만 돌려준다.

    "신청기간: … / 신청방법: … / 승인: …" 처럼 라벨이 불릿마다 붙은 지침(유연근무제)과
    "○ 카드사용 ⇨ … ⇨ 지급처리" 처럼 흐름을 불릿으로 적은 지침(맞춤형복지 기준)이 이 모양이다.
    """
    lines = _lines(text)
    best: list[str] = []
    for index, line in enumerate(lines):
        plain = _strip_bullet(line).strip()
        if not (2 <= len(plain) <= 40) or not any(head in plain for head in _PROC_HEAD):
            continue
        if _TOC_LIKE.search(plain) or _PAGE_NO_TAIL.search(plain):
            continue  # 목차 줄 — 제목이 아니라 차례다
        if any(word in plain for word in _NOT_PROC_HEAD):
            continue
        items: list[str] = []
        blank = 0
        for raw in lines[index + 1 : index + 18]:
            if not raw.strip():
                blank += 1
                if blank >= 2:
                    break
                continue
            item = _SPACES.sub(" ", _strip_bullet(raw).replace("|", " ")).strip()
            if not item:
                continue
            if _SECTION_HEAD.match(raw) or (len(item) <= 40 and any(head in item for head in _PROC_HEAD)):
                break  # 다음 절차 제목 — 이 묶음은 끝
            if len(item) > 120:
                continue
            items.append(item)
            blank = 0
        steps = [item for item in items if _is_action_step(item, sentences=True)]
        # 제목 줄 자체도 단계일 때가 있다("복지점수 청구")
        if len(steps) > len(best):
            best = steps
    return best[:8]


# ── 지침형 절차: Ⅲ·Ⅳ 목차 아래 불릿 · 표 행 ─────────────────
# 지침·운영계획은 절차를 "추진절차" 라벨로도, `Ⅲ. 신청 및 승인` 목차 아래 ‣ 불릿으로도,
# `신청 | 담당자 | 내용` 표로도 적는다. 라벨·ⓐ~ⓘ 만 보면 이런 지침은 절차가 비어
# "이 글은 절차가 없어요" 가 된다(2026-12-05).
_SECTION_HEAD = re.compile(
    r"^(?:(?:\u2160|\u2161|\u2162|\u2163|\u2164|\u2165|\u2166|\u2167|\u2168|\u2169|I{1,3}V?|V?I{1,3})[.\s·]{0,4}"
    r"|제\s*\d+\s*[장절][.\s]{0,4})\s*(?P<title>[^\n]{0,30})$"
)
# 이 목차는 절차를 담는다 — 제목에 이 낱말이 있어야 그 아래 줄을 단계로 본다
_SECTION_WORDS = ("절차", "신청", "승인", "검토", "심사", "청구", "지급", "제출", "배정", "정산")
# 표 형식 절차의 머리행·단계 이름
_TABLE_HEADER = {
    "단계", "구분", "구 분", "절차", "추진절차", "순서", "담당", "담당자", "내용", "비고", "비 고",
    "기관", "주관", "대상", "시기", "일정", "처리", "단계명", "구분\n",
}


def _section_steps(text: str) -> list[str]:
    """`Ⅲ. 신청 및 승인` 목차 아래 불릿(‣·○·-) 줄들 — 지침형 자료의 실제 모양.

    절차를 담은 목차가 여럿이면 "단계로 읽히는 줄" 이 가장 많은 묶음을 고른다(목차·정의 절은 버린다).
    """
    groups: list[list[str]] = []
    current: list[str] | None = None
    for line in _lines(text):
        plain = _strip_bullet(line)
        head = _SECTION_HEAD.match(line) or _SECTION_HEAD.match(plain)
        if head:
            title = _clean(head.group("title")).strip(" .·:：-")
            current = [] if title and any(word in title for word in _SECTION_WORDS) else None
            if current is not None:
                groups.append(current)
            continue
        if current is None:
            continue
        item = _SPACES.sub(" ", _strip_bullet(line).replace("|", " ")).strip()
        if 2 <= len(item) <= 100:
            current.append(item)
        if len(current) >= 12:
            current = None
    best: list[str] = []
    for group in groups:
        steps = [item for item in group if _is_action_step(item, sentences=True)]
        if len(steps) > len(best):
            best = steps
    return best[:8]


def _table_steps(text: str) -> list[tuple[str, str]]:
    """표 행을 단계로 — `| 신청 | 교직원 | 신청서를 학교장에게 제출 |` → ("신청 — …", "신청자").

    머리행(`구분|내용|담당`)과 날짜만 있는 일정표는 단계가 아니다. 단계 이름(신청·검토·승인) 칸은
    이미 "이 순서" 를 말하므로 action 앞에 붙여 "신청 — 신청서 작성" 으로 읽히게 하고,
    담당 칸(교직원·학교장·행정실)이 있으면 그 단계의 주어로 쓴다.
    """
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    header: list[str] = []
    stage_headers = ("단계", "절차", "추진절차", "담당", "담당자", "주관", "기관", "처리", "업무")
    for line in _lines(text):
        if "|" not in line:
            continue
        cells = [_SPACES.sub(" ", cell).strip(" .·-") for cell in line.strip().strip("|").split("|")]
        cells = [cell for cell in cells if cell]
        if len(cells) < 2:
            continue
        if cells[0] in _TABLE_HEADER or cells[0].replace(" ", "") in _TABLE_HEADER:
            header = cells
            continue
        # 머리행이 단계·담당을 말하지 않는 표는 절차 표가 아니다 —
        # 변경사항(년도별 기준금액·변경내용·적용시기) 표가 "① — ‣ … 추가" 를 단계로 올렸다(2026-12-06 goegn 1358668)
        if not any(word in cell.replace(" ", "") for cell in header for word in stage_headers):
            continue
        if any(word in cells[0].replace(" ", "") for word in _DOC_LABEL_CELL):
            continue  # 제출서류 행 — 단계가 아니라 `_docs_from_table` 이 맡는다
        if _SCHEDULE_DATE.search(cells[0]) or _SCHEDULE_DATE.search(cells[-1]):
            continue
        # 단계 이름(짧은 칸) + "무엇을 하는지" 가 있는 칸 + 담당 칸
        stage = cells[0] if len(cells[0]) <= 8 else ""
        body_cell = next((cell for cell in cells[1:] if _is_action_step(cell)), "")
        if stage and body_cell:
            # "검토 — 근무 계획 검토 후 …" 처럼 같은 말이 겹치면 단계 이름은 붙이지 않는다
            action = body_cell if stage in body_cell else f"{stage} — {body_cell}"
        elif body_cell:
            action = body_cell
        elif _is_action_step(cells[0]) and len(cells[0]) > 8:
            action = cells[0]
        else:
            continue
        action = _SPACES.sub(" ", action)[:100]
        if action in seen:
            continue
        seen.add(action)
        actor = next((cell for cell in cells[1:] if cell != body_cell and _actor(cell)), "")
        out.append((action, _actor(actor) or _actor(action)))
        if len(out) >= 8:
            break
    return out if len(out) >= 2 else []


def _actor(action: str) -> str:
    """누가 하는 일인가 — 문장 첫머리의 주어를 먼저 본다.

    "신청자는 유연근무 신청서를 … 학교장에게 제출한다" 는 신청자가 하는 일이다. 예전에는
    '학교장' 낱말만 보고 행정실·학교장으로 잡아, 단계마다 담당이 뒤바뀌었다(2026-12-05).
    """
    plain = action.strip()
    if plain.startswith(("신청자", "교직원", "본인", "신청인", "근로자")):
        return "신청자"
    if plain.startswith(("학교장", "교장")):
        return "학교장"
    if plain.startswith(("행정실", "담당부서", "담당자", "기관운영자", "인사담당")):
        return "행정실"
    # "학교장에게 제출" 은 받는 사람이다 — 주어로 오해하지 않게 조사 붙은 말은 뺄고 본다
    rest = re.sub(r"\S{0,8}에게", "", plain)
    if "학교장" in rest:
        return "학교장"
    if any(word in rest for word in ("행정실", "담당부서", "담당자", "기관운영자", "인사담당")):
        return "행정실"
    if any(word in rest for word in ("신청자", "교직원", "본인", "신청인")):
        return "신청자"
    return ""


def _system(action: str) -> str:
    found = _SYSTEM_IN_LINE.search(action)
    if not found:
        return ""
    name = found.group(1)
    return "NEIS" if name == "나이스" else ("K-에듀파인" if name == "에듀파인" else name)


def _approval_path(text: str) -> str:
    school = ("학교장" in text and "결재" in text) or "내부결재" in text
    office = ("교육지원청" in text or "교육청" in text) and ("제출" in text or "공문" in text)
    system = any(word in text for word in ("복지포털", "시스템에서 신청", "본인 직접 신청", "직접 신청"))
    if school and office:
        return "mixed"
    if school:
        return "school"
    if office:
        return "office"
    if system:
        return "system"
    return "unknown"


def _approval_note(text: str) -> str:
    """결재선을 말한 문장 — '결재' 와 제출·상신·승인이 함께 있는 줄만."""
    for line in _lines(text):
        plain = _strip_bullet(line)
        if not plain or len(plain) > 110 or "|" in plain:
            continue
        if "결재" in plain and any(word in plain for word in ("제출", "상신", "승인", "올려", "올린")):
            return plain[:110]
    return ""


def _practice_docs(text: str) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for item in _documents(text):
        form_match = _FORM_NO.search(item)
        form = _clean(form_match.group(1)) if form_match else ""
        name = _clean(_FORM_NO.sub("", item)).strip(" (),·[]")
        if not name or len(name) < 2:
            continue
        row = {"name": name[:80], "form": form[:20], "when": "항상"}
        if row not in out:
            out.append(row)
        if len(out) >= PRACTICE_DOCS_MAX:
            break
    return out


# 표로 적은 제출서류 — `| 제출서류 | 신청서, 재직증명서 |`
_DOC_LABEL_CELL = ("제출서류", "구비서류", "첨부서류", "신청서류", "준비서류", "필요서류", "제출물")


def _docs_from_table(text: str) -> list[dict[str, str]]:
    """표 행의 제출서류 칸을 서류 목록으로 — 지침·운영계획은 서류도 표로 적는다."""
    out: list[dict[str, str]] = []
    for line in _lines(text):
        if "|" not in line:
            continue
        cells = [_SPACES.sub(" ", cell).strip(" .·-") for cell in line.strip().strip("|").split("|")]
        cells = [cell for cell in cells if cell]
        if len(cells) < 2:
            continue
        label = cells[0].replace(" ", "")
        if not any(word in label for word in _DOC_LABEL_CELL):
            continue
        for cell in cells[1:]:
            for chunk in re.split(r"[,、·/]|\s및\s", cell):
                name = _clean(chunk).strip(" .·-()[]")
                if not (2 <= len(name) <= 40):
                    continue
                if name.replace(" ", "") in _PLACEHOLDER:
                    continue
                form_match = _FORM_NO.search(chunk)
                # 2026-12-14: 표 칸에 이름과 붙임 번호가 붙어 있으면(`채용서류 반환청구서붙임 1-4`)
                # 이름에도 번호가 남아 화면에서 배지와 겹쳤다 — 번호는 form 으로만 보낸다.
                if form_match:
                    name = _clean(_FORM_NO.sub("", name)).strip(" (),·-[]") or name
                row = {"name": name[:80], "form": (_clean(form_match.group(1))[:20] if form_match else ""), "when": "항상"}
                if row not in out:
                    out.append(row)
                if len(out) >= PRACTICE_DOCS_MAX:
                    return out
    return out


def _practice_docs_from_steps(steps: list[str]) -> list[dict[str, str]]:
    """서류 라벨이 없어도 절차 문장에 적힌 신청서·증명서는 챙길 서류다 (원문에 있는 것만)."""
    out: list[dict[str, str]] = []
    for action in steps:
        form_match = _FORM_NO.search(action)
        form = _clean(form_match.group(1)) if form_match else ""
        for match in re.finditer(r"(신청서|신청\s*서식|동의서|확인서|재직증명서|경력증명서|통장\s*사본|진단서)", action):
            name = _SPACES.sub(" ", match.group(1))
            row = {"name": name[:80], "form": form[:20], "when": "항상"}
            if row not in out:
                out.append(row)
    return out[:PRACTICE_DOCS_MAX]


def _practice_season(text: str) -> dict[str, str] | None:
    for line in _lines(text):
        plain = _strip_bullet(line)
        if not plain or len(plain) > 120 or "|" in plain:
            continue
        if "방학" in plain and any(word in plain for word in ("가능", "허용", "신청", "사용", "지급")):
            return {"vacation": "가능", "semesterStart": "", "note": plain[:120]}
        if any(word in plain for word in ("학기 초", "학기초", "개학")) and any(
            word in plain for word in ("신청", "일괄", "지급", "처리")
        ):
            return {"vacation": "", "semesterStart": "", "note": plain[:120]}
    return None


def _practice_systems(text: str) -> list[dict[str, str]]:
    """원문에 메뉴 경로(`NEIS > 복무 > 휴가신청`)가 적힌 줄만."""
    out: list[dict[str, str]] = []
    for line in _lines(text):
        plain = _strip_bullet(line)
        if not plain or "|" in plain:
            continue
        for match in _SYSTEM_PATH.finditer(plain):
            name = match.group(1)
            system = "NEIS" if name == "나이스" else ("K-에듀파인" if name == "에듀파인" else name)
            path = re.split(r"\s*(?:에서|클릭|선택|메뉴|\.|。|,)\s*", _clean(match.group(2)))[0]
            path = path.strip(" :·-")[:40]
            row = {"system": system, "path": path[:80], "note": ""}
            if path and row not in out:
                out.append(row)
        if len(out) >= 3:
            break
    return out


def _practice_basis(text: str, from_label: str, steps: list[str], approval_note: str) -> list[dict[str, str]]:
    quote = ""
    for line in _lines(text):
        plain = _strip_bullet(line).replace("|", " ")
        plain = _SPACES.sub(" ", plain).strip()
        if _NUMBERED.search(line) and 6 <= len(plain) <= 200:
            quote = plain[:200]
            break
    if not quote:
        quote = approval_note[:200]
    # 절차가 Ⅲ·Ⅳ 목차나 표에서 온 경우에는 번호 줄이 없다 — 첫 단계 문장을 근거로 남긴다
    if not quote and steps:
        quote = _SPACES.sub(" ", steps[0]).strip()[:200]
    return [{"quote": quote, "from": from_label[:80]}] if quote else []


def build_practice(program: dict[str, Any], *, seed: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """글 하나(dict) → guide.practice. 원문에 없으면 None / confidence none.

    practice_text(절차 표시 주변)를 먼저 보고, 없으면 attachment_text 로 내려간다.
    시드(practice_seed.json)가 맞으면 규칙 결과를 덮어쓴다 — 사람이 확인한 값이 더 정확하다.
    """
    override = _seed_for(program, seed if seed is not None else load_practice_seed())
    if override is not None:
        return override

    text = _clean(program.get("practice_text") or "") or ""
    raw_text = (program.get("practice_text") or "").strip()
    body = raw_text or rule_text(program.get("attachment_text")).strip()
    if not body:
        return None
    del text

    # ①~⑳ 은 법령 조문 번호로도 쓰인다 — 조문 표식이 있는 문서에서는 먼저 ⇩ 흐름을 본다
    numbered: list[str] = []
    flow: list[tuple[str, str]] = []
    # 절차라고 밝힌 제목(`신청 및 승인`·`청구 절차`) 아래 불릿이 가장 믿을 만한 절차다
    block = _procedure_block(body)
    if _STATUTE_HINT.search(body):
        flow = _flow_steps(body)
        if not _flow_ok(flow):
            flow = []
    if len(flow) < 2 and len(block) < 2 and not _STATUTE_HINT.search(body):
        # 번호 목록은 절차 목록일 때만 — 절반도 단계로 안 읽히면 조문·목록이다
        numbered = _numbered_steps(body, min_ratio=0.6)
        if len(numbered) < 2:
            flow = [item for item in _flow_steps(body) if _is_action_step(item[0])]
            if not _flow_ok(flow):
                flow = []
    if len(flow) < 2 and len(block) >= 2:
        numbered = block
    if len(numbered) < 2 and len(flow) < 2:
        numbered = _label_steps(body)
    # 라벨·ⓐ~ⓘ 이 없는 지침은 Ⅲ·Ⅳ 목차 아래 불릿, 또는 표 행으로 절차를 적는다 (2026-12-05)
    table_rows: list[tuple[str, str]] = []
    if len(numbered) < 2 and len(flow) < 2:
        numbered = _section_steps(body)
    if len(numbered) < 2 and len(flow) < 2:
        table_rows = _table_steps(body)
        numbered = [action for action, _ in table_rows]
    # 날짜·부서만 있는 일정표는 단계로 올리지 않는다 — "1. 9.18. 학교" 가 순서처럼 보이면 안 된다
    candidates = [action for action, _ in flow] if len(flow) >= 2 else list(numbered)
    schedule_only = _looks_like_schedule(candidates)
    if schedule_only:
        numbered = []
        flow = []
    if flow and len(flow) >= 2:
        steps = [
            {"n": index + 1, "actor": _actor(action + note), "action": action[:120], "system": _system(action + note), "note": note[:200]}
            for index, (action, note) in enumerate(flow[:8])
        ]
    else:
        table_actors = {action: actor for action, actor in table_rows}
        steps = [
            {
                "n": index + 1,
                "actor": table_actors.get(action) or _actor(action),
                "action": action[:120],
                "system": _system(action),
                "note": "",
            }
            for index, action in enumerate(numbered[:8])
        ]
    approval_path = _approval_path(body)
    approval_note = _approval_note(body)
    docs = _practice_docs(body) or _docs_from_table(body) or _practice_docs_from_steps(numbered or [action for action, _ in flow])
    season = _practice_season(body)
    systems = _practice_systems(body)
    attachments = program.get("attachments") or []
    from_label = _clean((attachments[0] or {}).get("name")) if attachments else ""
    basis = _practice_basis(body, from_label or "원문 첨부", numbered, approval_note)

    if not (steps or approval_note or docs or season or systems):
        # 글자가 거의 없는 스캔 PDF 등 — 화면은 블록을 숨기고 첨부 파일을 직접 보게 한다
        empty: dict[str, Any] = {"version": PRACTICE_VERSION, "confidence": "none"}
        if schedule_only:
            empty["reason"] = "schedule"
        return empty

    # ⇩ 흐름에 결재·승인 단계가 있으면 원문에서 결재선을 확인한 것이라 high 로 본다
    flow_approval = bool(flow) and len(flow) >= 2 and any(
        ("결재" in action) or ("승인" in action) for action, _ in flow
    )
    # 단계마다 담당(신청자·행정실·학교장)이 적혀 있으면 원문이 절차를 그린 것이다
    step_actors = any(step.get("actor") for step in steps)
    high = len(steps) >= 2 and (approval_path != "unknown" or bool(docs) or bool(systems) or flow_approval or step_actors)
    result = {
        "version": PRACTICE_VERSION,
        "approvalPath": approval_path,
        "approvalNote": approval_note,
        "steps": steps,
        "docs": docs,
        "season": season,
        "neis": systems,
        "basis": basis,
        "confidence": "high" if high else "low",
    }
    if schedule_only:
        # 규칙으로 "절차 없음"을 확인한 경우다 — 다음 단계(merge_guide)가 옛 절차를 되살리지 않게 표시한다
        result.update({"approvalPath": "unknown", "approvalNote": "", "steps": [], "confidence": "none", "reason": "schedule"})
    return result
