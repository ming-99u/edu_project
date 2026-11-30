"""2차 가공 — 게시글·첨부 본문에서 교직원이 먼저 찾는 값을 뽑아 해설(guide)로 만든다.

교육청 게시판 글은 공고문이 아니라 지침·운영계획인 경우가 많다. 그래서 "지원 한도·금리"가 아니라
다음 다섯 가지를 뽑는다.

  quick          누가 · 얼마 · 언제 · 어디서 (상단 4칸)
  checklist      대상 문장을 질문으로 바꾼 확인 목록
  documents      준비서류(제출서류·붙임 서식)
  mistakes       놓치기 쉬운 점(마감·이월·환수·중복)
  faq            기간·문의처럼 반복해서 묻는 것 — **본문에 있는 값만**
  forms          첨부 서식 다운로드 링크 (guide.forms)

규칙 기반이라 키 없이 CI 에서 돈다. 못 뽑은 칸은 비워 두고 화면에서 숨긴다 — 추측값을 만들지 않는다.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

GUIDE_VERSION = 1

_SPACES = re.compile(r"[ \t\u00a0]+")
_PAGE_NO = re.compile(r"^(?:-\s*\d+\s*-|\d+\s*/\s*\d+|page\s*\d+|\d{1,3})$", re.I)
_BULLET = re.compile(r"^(?:[○◦❍•·∙▶▷❏☞◇◆□■◈※*\-–—✔✓‣ㅁ]|[①-⑳]|[가-하][.)]|\d{1,2}[.)])\s*")
_DATE = re.compile(r"20\d{2}\s*[.\-/년]\s*\d{1,2}\s*[.\-/월]\s*\d{1,2}")
_PLACEHOLDER = {
    "첨부파일", "첨부파일없음", "첨부없음", "해당없음", "없음", "서식", "붙임", "별첨",
}
_FORM_EXT = (".hwp", ".hwpx", ".hml", ".pdf", ".docx", ".xlsx", ".pptx", ".zip", ".alz")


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


def _after(text: str, labels: tuple[str, ...], *, max_items: int = 3, max_chars: int = 160) -> list[str]:
    """`적용 대상` 같은 라벨 뒤에 오는 항목 줄을 모은다 (라벨 줄 + 다음 불릿 줄들)."""
    lines = _lines(text)
    picked: list[str] = []
    for index, line in enumerate(lines):
        plain = _strip_bullet(line)
        if not any(plain.startswith(label) or f"{label}:" in plain for label in labels):
            continue
        # 같은 줄에 값이 있으면 그 값부터
        for label in labels:
            if f"{label}:" in plain:
                picked.append(plain.split(f"{label}:", 1)[1].strip())
                break
            if plain.startswith(label):
                rest = plain[len(label):].strip(" :：-")
                if rest:
                    picked.append(rest)
                break
        for follower in lines[index + 1 : index + 1 + max_items * 2]:
            # 불릿(❍○•-※)으로 이어진 항목만 같은 목록으로 본다. "5. 적용 제외" 같은
            # 다음 절 제목에서 멈춰야 제외 대상을 "대상"으로 잘못 넣지 않는다.
            if not re.match(r"^[○◦❍•·∙▶▷❏☞◇◆□■◈※*\-–—✔✓‣]\s*", follower):
                break
            item = _strip_bullet(follower)
            if 2 <= len(item) and "|" not in item:
                picked.append(item)
            if len(picked) >= max_items:
                break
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


def _figure(text: str) -> str:
    """금액·점수처럼 숫자가 있는 첫 문장 — '얼마' 칸.

    표 행(값 | 값)은 문장이 아니라 조각이라 먼저 거른다. 점수·지원금액을 직접 말한 줄을 우선한다.
    """
    candidates = [
        _strip_bullet(line)
        for line in _lines(text)
        if "|" not in line and 6 <= len(_strip_bullet(line)) <= 110
    ]
    preferred = ("기본복지점수", "복지점수", "지원금액", "지원 한도", "지원한도", "지원 내용", "월 ")
    for line in candidates:
        if any(word in line for word in preferred) and re.search(r"\d[\d,.]*\s*(?:점|원|만원|천원)", line):
            return line[:100]
    for line in candidates:
        if re.search(r"\d[\d,.]*\s*(?:점|원|만원|천원)", line) and any(
            word in line for word in ("지원", "한도", "금액", "수당", "급여", "예산")
        ):
            return line[:100]
    return ""


def _period(text: str) -> str:
    """적용·운영·신청·청구 기간 문장 — '언제' 칸."""
    for line in _lines(text):
        plain = _strip_bullet(line)
        if any(word in plain for word in ("적용기간", "운영기간", "신청기간", "청구기간", "접수기간", "사용기간", "제출기간")):
            dates = _DATE.findall(plain)
            if dates:
                return plain[:120]
    for line in _lines(text):
        plain = _strip_bullet(line)
        dates = _DATE.findall(plain)
        if 2 <= len(dates) and "~" in plain and len(plain) <= 120:
            return plain[:120]
    return ""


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


def _documents(text: str) -> list[str]:
    items = _after(text, ("제출서류", "구비서류", "첨부서류", "신청서류", "제출 서류"), max_items=8, max_chars=80)
    if items:
        return items
    # 서식 이름만 따로 적힌 경우 (붙임1, 서식2 …)
    out: list[str] = []
    for line in _lines(text):
        plain = _strip_bullet(line)
        if re.match(r"^\[?\s*(?:붙임|서식)\s*\d*\]?\s*[.:]?\s*\S", plain) and len(plain) <= 90:
            out.append(plain)
        if len(out) >= 6:
            break
    return out


def _mistakes(text: str) -> list[str]:
    out: list[str] = []
    for line in _lines(text):
        plain = _strip_bullet(line)
        if len(plain) < 10 or len(plain) > 160 or "|" in plain:
            continue
        if any(word in plain for word in ("이월되지 않", "이월 불가", "환수", "중복", "마감", "반드시", "미사용", "기한 내", "제외")):
            if plain not in out:
                out.append(plain)
        if len(out) >= 4:
            break
    return out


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


def build_guide(program: dict[str, Any], *, generated_at: dt.datetime | None = None) -> dict[str, Any]:
    """글 하나(dict) → 2차 가공 결과(guide). 순수 함수 — 네트워크·키 없이 돈다."""
    text = (program.get("attachment_text") or "").strip()
    body = "\n".join(filter(None, [str(program.get("summary") or ""), text]))
    name = _clean(program.get("name"))
    org = _clean(program.get("provider") or program.get("agency") or "")
    url = _clean(program.get("url") or "")

    targets = _after(body, ("적용 대상", "지원 대상", "신청 대상", "대상자", "대상"), max_items=4, max_chars=110)
    figure = _figure(text)
    period = _period(text) or _clean(program.get("deadline") or program.get("apply_end") or "")
    contact = _contact(text)
    documents = _documents(text)
    mistakes = _mistakes(text)
    forms = _forms(list(program.get("attachments") or []))

    quick: dict[str, str] = {}
    if targets:
        quick["who"] = targets[0][:100]
    if figure:
        quick["amount"] = figure
    if period:
        quick["when"] = period
    if org:
        quick["where"] = f"{org} 홈페이지"

    faq: list[dict[str, str]] = []
    if period:
        faq.append({"q": "언제까지 신청하나요?", "a": period})
    if documents:
        faq.append({"q": "무엇을 준비해야 하나요?", "a": " · ".join(documents[:4])})
    if contact:
        faq.append({"q": "어디에 문의하나요?", "a": contact})
    if program.get("amount") and not figure:
        faq.append({"q": "얼마나 지원되나요?", "a": _clean(program.get("amount"))})

    headline = name[:80]
    if figure:
        headline = f"{headline} — {figure[:60]}"

    summary_lines = [line for line in _lines(text) if 20 <= len(line) <= 160 and not line.startswith(("|", "["))][:3]

    guide: dict[str, Any] = {
        "version": GUIDE_VERSION,
        "generated_at": (generated_at or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="seconds"),
        "headline": headline,
        "quick": quick,
        "checklist": _checklist(targets),
        "checklistMode": "all" if _checklist(targets) else "all",
        "documents": documents,
        "mistakes": mistakes,
        "faq": faq,
        "forms": forms,
        "sources": ([{"label": f"{org} 원문" if org else "원문", "url": url}] if url.startswith("https://") else []),
        "attachment_summary": " ".join(summary_lines)[:400],
        "contact": contact,
        "target_raw": targets,
    }
    # 빈 칸은 싣지 않는다 — 화면이 "없음"을 그리지 않게
    for key in ("checklist", "documents", "mistakes", "faq", "forms", "sources"):
        if not guide.get(key):
            guide.pop(key, None)
    if not quick:
        guide.pop("quick", None)
    if not _checklist(targets):
        guide.pop("checklistMode", None)
    return guide


def columns_from_guide(guide: dict[str, Any]) -> dict[str, Any]:
    """guide → programs 의 개별 컬럼(2차 가공 반영용)."""
    return {
        "attachment_summary": guide.get("attachment_summary", ""),
        "amount": (guide.get("quick") or {}).get("amount", ""),
        "target": (guide.get("quick") or {}).get("who", ""),
        "documents": list(guide.get("documents") or []),
        "pitfalls": list(guide.get("mistakes") or []),
        "guide": guide,
    }
