"""2차 가공 결과 검증 — 이 해설을 공개해도 되는가.

교원모아의 해설은 복지모아와 달리 "한도·금리"가 아니라 **누가·얼마·언제·어디서 + 실무 절차**다.
그래서 검증도 그 모양을 본다: 공고문 첨부를 읽었는가, 상단 4칸 중 2칸 이상이 찼는가(어디서 만 있는
글은 안내가 없다), 절차·서류·함정 중 하나라도 있는가.

원칙
  * 판정은 `guide.quality` 에 남긴다 — 왜 공개하지 않았는지 로그·대기열·보고에서 읽을 수 있게.
  * 고치지 않는다. 규격을 넘으면 잘라 내지 않고 문제로 돌려준다.
  * 새 글이 공개되지 않는다고 해서 이미 공개된 글을 지우지 않는다(호출부가 정한다 — apply 단계는 건너뛰기만 한다).

공개 조건(`check(...)["ok"]`)
  1) 공고문 첨부를 실제로 읽었다 — `attachment_chars >= MIN_ATTACHMENT_CHARS`
  2) `headline` 이 있다
  3) `quick`(누가·얼마·언제·어디서) 중 2칸 이상이 찼거나 실무 절차(`practice`)가 있다
  4) 규격 위반(길이·HTML·마크다운)이 없다
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

GUIDE_VERSION = 1

HEADLINE_MAX = 120
QUICK_KEYS = ("who", "amount", "when", "where")
QUICK_ITEM_MAX = 200
MIN_QUICK = 2
MIN_ATTACHMENT_CHARS = 200
MISTAKES_MAX = 5
MISTAKE_ITEM_MAX = 250
DOCUMENTS_MAX = 10
DOCUMENT_ITEM_MAX = 120

_HTML = re.compile(r"<[a-zA-Z/!]")
_SPACES = re.compile(r"\s+")


def _text(value: Any) -> str:
    return _SPACES.sub(" ", str(value or "")).strip()


def _bad_markup(value: str) -> bool:
    return bool(_HTML.search(value)) or "**" in value


def check(
    guide: dict[str, Any] | None,
    *,
    attachment_chars: int | None = None,
    checked_at: dt.datetime | None = None,
) -> dict[str, Any]:
    """해설 하나를 공개 기준으로 본다 — 고치지 않고 판정만 돌려준다."""
    problems: list[str] = []
    guide = guide if isinstance(guide, dict) else {}
    chars = int(attachment_chars if attachment_chars is not None else guide.get("attachment_chars") or 0)

    headline = _text(guide.get("headline"))
    if not headline:
        problems.append("headline 이 비어 있음")
    elif len(headline) > HEADLINE_MAX:
        problems.append(f"headline 이 {len(headline)}자 (최대 {HEADLINE_MAX}자)")
    elif _bad_markup(headline):
        problems.append("headline 에 HTML·마크다운 기호")

    if chars < MIN_ATTACHMENT_CHARS:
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

    if filled < MIN_QUICK and not has_practice:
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
                if _bad_markup(text):
                    problems.append("mistakes 항목에 HTML·마크다운 기호")
                    break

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
        "quick_filled": filled,
        "practice": has_practice,
        "attachment_chars": chars,
        "checked_at": checked,
    }


def publishable(guide: dict[str, Any] | None) -> bool:
    """이 해설을 공개해도 되는가. 검증 기록이 없으면 공개하지 않는다(먼저 검증한다)."""
    quality = (guide or {}).get("quality") if isinstance(guide, dict) else None
    return bool(isinstance(quality, dict) and quality.get("ok"))


def annotate(guide: dict[str, Any], *, attachment_chars: int | None = None) -> dict[str, Any]:
    """guide 에 quality 를 붙여 돌려준다(같은 dict 를 고친다)."""
    guide["quality"] = check(guide, attachment_chars=attachment_chars)
    return guide


def pending_reason(guide: dict[str, Any] | None) -> str:
    """공개하지 않을 때 사람에게 보여 줄 한 줄 — 로그·보고에 그대로 쓴다."""
    quality = (guide or {}).get("quality") if isinstance(guide, dict) else None
    problems = (quality or {}).get("problems") if isinstance(quality, dict) else None
    return " · ".join(problems[:3]) if problems else "검증 기록 없음"
