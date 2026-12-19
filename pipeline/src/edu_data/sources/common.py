"""게시판 어댑터가 함께 쓰는 '글 하나 → NormalizedProgram' 규칙.

전자정부 표준프레임워크(`egov_board.py`)·오픈웍스(`openworks.py`)·전북 CMS(`jbe.py`)는
화면 생김새만 다르고, 글 하나에서 뽑을 값(분류·기간·대상·금액·문의처·첨부)은 같다.
그 규칙을 여기 한 번만 적어 두고 어댑터가 부른다.
"""

from __future__ import annotations

import datetime as dt
import urllib.parse
from typing import Any

from .. import normalize
from ..models import NormalizedProgram


def make_program(
    *,
    source_code: str,
    source_label: str,
    source_id: str,
    url: str,
    title: str,
    body_text: str,
    org: str,
    region: str,
    default_category: str,
    posted_at: str | None = None,
    views: int = 0,
    author: str = "",
    attachments: list[dict[str, str]] | None = None,
) -> NormalizedProgram:
    title = normalize.tidy_title(title)
    posted_iso = posted_at or dt.date.today().isoformat()
    category = normalize.classify(title, body_text, default=default_category)
    # 해 없는 표 행("접수기간 | 12. 9. ~ 12. 15.")은 게시일의 해를 물려받는다
    start, end = normalize.parse_period(f"{title}\n{body_text}", posted_at=posted_iso)
    deadline = normalize.parse_deadline(body_text, posted_at=posted_iso) or end
    summary = " ".join(normalize.split_sentences(body_text, limit=2))[:300]
    extras: dict[str, Any] = {
        "board": source_label,
        "site": urllib.parse.urlsplit(url).netloc,
        "body_text": body_text[:4000],
    }
    # 게시일보다 1년 이상 뒤인 날짜 — 요일로 확인하지 못한 연도 오기 후보를 남긴다(2026-12-19)
    if any(normalize.future_date_suspect(value, posted_at=posted_iso) for value in (start, end, deadline)):
        extras["date_suspect"] = True
    # 1차로 본문에서 라벨 뒤 값을 뽑는다 — 2차 가공(refine)이 없을 때 화면이 쓰는 값
    from .egov_board import extract_amount, extract_apply_method, extract_contact, extract_target

    return NormalizedProgram(
        source=source_code,
        source_id=source_id,
        name=title,
        url=url,
        category=category,
        region=region,
        provider=org,
        agency=org,
        contact=extract_contact(body_text),
        target=extract_target(body_text),
        amount=extract_amount(body_text),
        summary=summary,
        apply_method=extract_apply_method(body_text),
        apply_start=start,
        apply_end=end,
        deadline=deadline,
        status=normalize.recruit_status(start, end),
        views=views,
        posted_at=posted_iso,
        author=author,
        attachments=attachments or [],
        updated_at=posted_iso,
        extra=extras,
    )
