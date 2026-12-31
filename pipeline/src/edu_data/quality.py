"""2차 가공 결과 검증 — 이 해설을 공개해도 되는가.

교원모아의 해설은 복지모아와 달리 "한도·금리"가 아니라 **누가·얼마·언제·어디서 + 실무 절차**다.
그래서 검증도 그 모양을 본다: 공고문 첨부를 읽었는가, 상단 4칸 중 2칸 이상이 찼는가(어디서 만 있는
글은 안내가 없다), 절차·서류·함정 중 하나라도 있는가.

다만 그 기준은 **공고형(모집·신청)** 글의 모양이다. 교육청 게시판에는 신청 공고보다 지침·운영계획·
단체협약 해설·내규 같은 **자료형** 글이 더 많고, 그런 글은 "얼마를 언제까지 신청"이 아니라
"누구에게 어떤 기준이 적용되는가"를 담는다. 자료형에 공고형 기준을 들이대면 적용대상·적용기간만
적힌 지침이 영영 공개되지 않는다(2026-12-05). 그래서 게이트를 둘로 나눈다.

원칙
  * 판정은 `guide.quality` 에 남긴다 — 왜 공개하지 않았는지 로그·대기열·보고에서 읽을 수 있게.
  * 고치지 않는다. 규격을 넘으면 잘라 내지 않고 문제로 돌려준다.
  * 새 글이 공개되지 않는다고 해서 이미 공개된 글을 지우지 않는다(호출부가 정한다 — apply 단계는 건너뛰기만 한다).

공개 조건(`check(...)["ok"]`) — 두 유형 모두
  0) 원문을 실제로 읽었다 — `attachment_chars >= MIN_ATTACHMENT_CHARS`,
     또는 공고형(`notice`)이고 게시판 본문이 `body_chars >= MIN_BODY_CHARS`
  1) `headline` 이 있다
  2) 아래 유형별 요약 조건을 넘었다
  3) 규격 위반(길이·HTML·마크다운)이 없다

유형별 요약 조건
  * 공고형(`notice`) — `quick`(누가·얼마·언제·어디서) 중 2칸 이상, 또는 실무 절차(`practice`)
  * 자료형(`material`·`form`) — 적용대상(`who`) 또는 적용기간(`when`) 중 1칸 이상
    (`deadline` — 지침에 적힌 청구 마감일 — 도 기간 근거로 센다)
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

# 글 유형 — 공고형(모집·신청) · 자료형(지침·운영계획·단체협약 해설·내규) · 서식형(서식·양식)
DOC_NOTICE = "notice"
DOC_MATERIAL = "material"
DOC_FORM = "form"

GUIDE_VERSION = 1

HEADLINE_MAX = 120
QUICK_KEYS = ("who", "amount", "when", "where")
QUICK_ITEM_MAX = 200
MIN_QUICK = 2
# 자료형(지침·자료·서식)은 "적용대상 또는 적용기간" 한 칸이면 공개한다 — 공고가 아니라 기준 문서다
MIN_QUICK_MATERIAL = 1
MATERIAL_KINDS = (DOC_MATERIAL, DOC_FORM)
MIN_ATTACHMENT_CHARS = 200
# 자료형 게이트 — 규칙이 원문에서 '누가·언제'를 못 찾아 보류한 글의 사유 문구 (2026-12-31).
# 이 문제 **하나만** 있고 첨부를 읽었으면 버리지 않고 AI 대기열로 넘긴다(material_for_ai).
MATERIAL_PERIOD_PROBLEM = "자료형인데 적용대상·적용기간이 모두 비어 있음(원문에서 한 칸은 확인해야 한다)"
# 공고형(notice)은 첨부 없이 **게시판 본문만** 있는 글이 있다 — 학교 시간강사·기간제 채용 공고처럼
# 네 줄(자격·분야·기간·연락처)이 전부인 글이다. 첨부 0자를 이유로 영구히 404 가 되면 사람에게
# 쓸모 있는 공고가 사라진다(2026-12-13 남문초 시간강사 pen-job-1186295). 본문이 이만큼 있으면
# 그 본문을 근거로 본다. 단, 상투어("자세한 사항은 붙임 참조")를 걷어 낸 뒤의 길이로 센다.
MIN_BODY_CHARS = 100
MISTAKES_MAX = 5
MISTAKE_ITEM_MAX = 250
# 함정 한 줄의 권장 길이 — 2026-12-18 화면(lib/detail-blocks.ts)이 함정 문자열을 80자에서 잘라
# “실제 마감은 12.23.(…”처럼 핵심 숫자가 사라졌다. 반영을 막지 않도록 경고(warnings)로만 남긴다.
PITFALL_ITEM_RECOMMENDED = 80
DOCUMENTS_MAX = 10
DOCUMENT_ITEM_MAX = 120

_HTML = re.compile(r"<[a-zA-Z/!]")
_SPACES = re.compile(r"\s+")

# ── 첨부 원문 덤프 가드 (2026-12-05) ─────────────────────────
# 화면 본문에 첨부 글자가 그대로 올라가면 읽을 수 없는 덩어리가 된다(공개 29건 중 7건).
# 본문을 새로 만들 때(`pipeline.body_html`) 막고, 여기서도 한 번 더 본다 — 규칙이 바뀌어도 회귀하지 않게.
DUMP_PARAGRAPH_CHARS = 800
_DUMP_DOTS = re.compile(r"(?:[·ㆍ‧•]\s*){3,}")
_DUMP_PAGE = re.compile(r"(?m)^\s*-\s*\d{1,4}\s*-\s*$")
_DUMP_FILE = re.compile(r"\[[^\]\n]{0,120}\.(?:hwp|hwpx|hml|pdf|docx?|xlsx?|pptx?)\]", re.I)
_PARAGRAPH = re.compile(r"<p[^>]*>(.*?)</p>", re.S | re.I)
_TAGS = re.compile(r"<[^>]+>")


def body_problems(body: str | None) -> list[str]:
    """본문(HTML 또는 글)이 첨부 원문 덤프인가 — 문제 목록(없으면 빈 목록).

    * 한 문단이 800자 이상 — 첨부 글자를 문단 나눔 없이 올린 모양
    * 목차 점선(`····`) — 지침 목차가 그대로 남은 모양
    * 쪽 번호(`- 12 -`) — PDF 쪽 표시가 본문에 남은 모양
    * 파일명 머리(`[…hwp]`·`[…pdf]`) — 첨부 파일 이름이 본문에 남은 모양
    """
    raw = str(body or "")
    if not raw.strip():
        return []
    problems: list[str] = []
    paragraphs = [part for part in _PARAGRAPH.findall(raw)] or raw.split("\n\n")
    longest = max((len(_SPACES.sub(" ", _TAGS.sub("", part)).strip()) for part in paragraphs), default=0)
    if longest >= DUMP_PARAGRAPH_CHARS:
        problems.append(f"본문 한 문단이 {longest}자 (최대 {DUMP_PARAGRAPH_CHARS}자) — 첨부 원문 덤프")
    # 태그를 줄바꿈으로 바꿔 문단 경계를 남긴다 — 쪽 번호(`- 12 -`)는 줄 하나로 판정한다
    plain_body = _TAGS.sub("\n", raw)
    if _DUMP_DOTS.search(plain_body):
        problems.append("본문에 목차 점선(····)이 남아 있음")
    if _DUMP_PAGE.search(plain_body):
        problems.append("본문에 쪽 번호(- 12 -)가 남아 있음")
    header = _DUMP_FILE.search(plain_body)
    if header:
        problems.append(f"본문에 첨부 파일명({header.group(0)[:40]})이 남아 있음")
    return problems


def _text(value: Any) -> str:
    return _SPACES.sub(" ", str(value or "")).strip()


def _bad_markup(value: str) -> bool:
    return bool(_HTML.search(value)) or "**" in value


def check(
    guide: dict[str, Any] | None,
    *,
    attachment_chars: int | None = None,
    body_chars: int | None = None,
    checked_at: dt.datetime | None = None,
    kind: str | None = None,
    content_html: str | None = None,
) -> dict[str, Any]:
    """해설 하나를 공개 기준으로 본다 — 고치지 않고 판정만 돌려준다."""
    problems: list[str] = []
    warnings: list[str] = []
    guide = guide if isinstance(guide, dict) else {}
    previous = guide.get("quality") if isinstance(guide.get("quality"), dict) else {}
    chars = int(
        attachment_chars
        if attachment_chars is not None
        else guide.get("attachment_chars") or previous.get("attachment_chars") or 0
    )
    # 게시판 본문 길이 — AI 2차 가공이 다시 검사할 때는 앞서 잰 값을 그대로 쓴다(첨부·본문은 안 바뀐다)
    body = int(body_chars if body_chars is not None else guide.get("body_chars") or previous.get("body_chars") or 0)
    doc_kind = str(kind or guide.get("doc_type") or DOC_NOTICE)
    material = doc_kind in MATERIAL_KINDS

    headline = _text(guide.get("headline"))
    if not headline:
        problems.append("headline 이 비어 있음")
    elif len(headline) > HEADLINE_MAX:
        problems.append(f"headline 이 {len(headline)}자 (최대 {HEADLINE_MAX}자)")
    elif _bad_markup(headline):
        problems.append("headline 에 HTML·마크다운 기호")

    body_basis = doc_kind == DOC_NOTICE and body >= MIN_BODY_CHARS
    if chars < MIN_ATTACHMENT_CHARS and not body_basis:
        problems.append(f"첨부 본문을 읽지 못함({chars}자) — 공고문을 읽지 않은 글은 공개하지 않는다")

    quick = guide.get("quick") if isinstance(guide.get("quick"), dict) else {}
    filled = 0
    for key in QUICK_KEYS:
        value = _text(quick.get(key))
        if not value:
            continue
        filled += 1
        if len(value) > QUICK_ITEM_MAX:
            problems.append(f"quick.{key} 가 {len(value)}자 (최대 {QUICK_ITEM_MAX}자)")
        if _bad_markup(value):
            problems.append(f"quick.{key} 에 HTML·마크다운 기호")

    practice = guide.get("practice") if isinstance(guide.get("practice"), dict) else {}
    has_practice = bool(practice) and practice.get("confidence") in ("high", "low") and bool(
        practice.get("steps") or practice.get("approvalNote")
    )

    if material:
        # 지침·자료형 — 적용대상 또는 적용기간 중 한 칸. 청구 마감일(deadline)도 기간 근거로 본다
        has_period = bool(_text(quick.get("when"))) or bool(guide.get("deadline"))
        if not (_text(quick.get("who")) or has_period):
            problems.append(MATERIAL_PERIOD_PROBLEM)
    elif filled < MIN_QUICK and not has_practice:
        problems.append(f"상단 요약이 {filled}칸(누가·얼마·언제·어디서 중 {MIN_QUICK}칸 이상) 이고 실무 절차도 없음")

    documents = guide.get("documents") or []
    if documents:
        if not isinstance(documents, list):
            problems.append("documents 는 문자열 배열이어야 함")
        else:
            if len(documents) > DOCUMENTS_MAX:
                problems.append(f"documents 가 {len(documents)}개 (최대 {DOCUMENTS_MAX}개)")
            for item in documents:
                text = _text(item)
                if len(text) > DOCUMENT_ITEM_MAX:
                    problems.append(f"documents 항목이 {len(text)}자 (한 항목 최대 {DOCUMENT_ITEM_MAX}자)")
                if _bad_markup(text):
                    problems.append("documents 항목에 HTML·마크다운 기호")
                    break

    mistakes = guide.get("mistakes") or []
    if mistakes:
        if not isinstance(mistakes, list):
            problems.append("mistakes 는 문자열 배열이어야 함")
        else:
            if len(mistakes) > MISTAKES_MAX:
                problems.append(f"mistakes 가 {len(mistakes)}개 (최대 {MISTAKES_MAX}개)")
            for item in mistakes:
                text = _text(item)
                if len(text) > MISTAKE_ITEM_MAX:
                    problems.append(f"mistakes 항목이 {len(text)}자 (한 항목 최대 {MISTAKE_ITEM_MAX}자)")
                elif len(text) > PITFALL_ITEM_RECOMMENDED:
                    warnings.append(
                        f"mistakes 항목이 {len(text)}자 (권장 {PITFALL_ITEM_RECOMMENDED}자 이내 — 화면에서 잘리지 않게 한 문장으로 줄인다)"
                    )
                if _bad_markup(text):
                    problems.append("mistakes 항목에 HTML·마크다운 기호")
                    break

    problems.extend(body_problems(content_html))

    for form in guide.get("forms") or []:
        if not isinstance(form, dict):
            problems.append("forms 항목이 객체가 아님")
            continue
        if not str(form.get("url") or "").startswith("https://"):
            problems.append(f"forms 주소가 https 가 아님: {str(form.get('url') or '')[:60]}")

    checked = (checked_at or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="seconds")
    return {
        "version": GUIDE_VERSION,
        "ok": not problems,
        "problems": problems[:12],
        "warnings": warnings[:12],
        "doc_type": doc_kind,
        "quick_filled": filled,
        "practice": has_practice,
        "attachment_chars": chars,
        "body_chars": body,
        "made_from": "attachment" if chars >= MIN_ATTACHMENT_CHARS else ("body" if body_basis else "none"),
        "checked_at": checked,
    }


def publishable(guide: dict[str, Any] | None) -> bool:
    """이 해설을 공개해도 되는가. 검증 기록이 없으면 공개하지 않는다(먼저 검증한다)."""
    quality = (guide or {}).get("quality") if isinstance(guide, dict) else None
    return bool(isinstance(quality, dict) and quality.get("ok"))


def material_for_ai(guide: dict[str, Any] | None) -> bool:
    """규칙 게이트에 걸린 **새 자료형(지침·자료·서식) 글**을 버리지 않고 AI 대기열로 넘겨도 되는가 (2026-12-31).

    왜: 자료형은 규칙 추출기가 적용대상·적용기간 한 칸만 찾으면 공개 자격이 생긴다. 그 한 칸을 못 찾으면
    apply_refined 가 그 글을 버려서 DB 에 저장되지 않았고, 그 글은 AI 대기열에도 오르지 못해 **영영 보류**
    였다(pen_welfare:1162036 — 2026-12-27부터 매일 같은 사유). 공개가 아니라 status='pending' 으로만
    저장해 AI 가 해설을 쓰게 한다 — AI 해설이 공개 검사(quality.check)를 통과해야 published 가 된다.

    과도한 완화를 막는 안전 가드(모두 만족해야 True):
      · 자료형(material·form)이고
      · 문제가 MATERIAL_PERIOD_PROBLEM **하나뿐** — 다른 문제(첨부 못 읽음·마크다운·길이·본문 덤프)가 없음
      · 첨부 본문을 읽었고(>= MIN_ATTACHMENT_CHARS)
      · 요약 제목(headline)이 있음
    """
    if not isinstance(guide, dict):
        return False
    q = guide.get("quality")
    if not isinstance(q, dict):
        return False
    if str(q.get("doc_type") or "") not in MATERIAL_KINDS:
        return False
    if list(q.get("problems") or []) != [MATERIAL_PERIOD_PROBLEM]:
        return False
    if int(q.get("attachment_chars") or 0) < MIN_ATTACHMENT_CHARS:
        return False
    return bool(_text(guide.get("headline")))


def annotate(
    guide: dict[str, Any],
    *,
    attachment_chars: int | None = None,
    body_chars: int | None = None,
    content_html: str | None = None,
) -> dict[str, Any]:
    """guide 에 quality 를 붙여 돌려준다(같은 dict 를 고친다). guide.doc_type 을 유형으로 쓴다."""
    guide["quality"] = check(
        guide,
        attachment_chars=attachment_chars,
        body_chars=body_chars,
        kind=guide.get("doc_type"),
        content_html=content_html,
    )
    guide["quality"]["body_checked"] = bool(content_html)
    return guide


def pending_reason(guide: dict[str, Any] | None) -> str:
    """공개하지 않을 때 사람에게 보여 줄 한 줄 — 로그·보고에 그대로 쓴다."""
    quality = (guide or {}).get("quality") if isinstance(guide, dict) else None
    problems = (quality or {}).get("problems") if isinstance(quality, dict) else None
    return " · ".join(problems[:3]) if problems else "검증 기록 없음"
