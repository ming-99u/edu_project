"""원문 전문을 조각으로 나눠 읽기 — 조각(split)·확인표(receipt)·전문 여부(is_full).

첨부에서 뽑은 글자는 자르지 않고 저장한다(`attachment_text`). AI 는 긴 원문을 PART_CHARS 조각으로
끊어 **끝까지** 읽고, 읽은 조각마다 받은 확인표(receipt)를 저장할 때 돌려준다 — 확인표가 모자라면
"다 읽지 않은 해설"이라 반영하지 않는다(ai_refine.apply).

모아 시리즈(교원모아·공공임대모아·비즈모아)가 같은 이름·같은 동작으로 쓴다. 네트워크·DB 없는 순수 함수다.
"""

from __future__ import annotations

import hashlib
from typing import Any

PART_CHARS = 15_000
# source-refill 이 못 읽은 파일을 다시 시도하는 횟수 — 이만큼 실패한 뒤에야 "못 읽는 파일"로 굳힌다(full)
REFILL_TRIES = 3


def split(text: str) -> list[str]:
    """원문을 PART_CHARS 이하 조각으로 — 문단(빈 줄, 없으면 줄바꿈) 경계에서 끊는다.

    한 문단이 조각보다 길면 그 문단만 강제로 자른다. 조각을 이어 붙이면 원문과 같다
    (공백뿐인 조각은 버리므로 공백만 다를 수 있다). 본문이 없으면 빈 목록.
    """
    rest = text or ""
    out: list[str] = []
    while len(rest) > PART_CHARS:
        window = rest[:PART_CHARS]
        cut = window.rfind("\n\n") + 2
        if cut < PART_CHARS // 2:  # 빈 줄이 없거나 너무 앞에 있다 — 줄바꿈에서 끊는다
            cut = window.rfind("\n") + 1
        if cut <= 0:  # 줄바꿈도 없는 긴 문단 — 이 문단만 강제 절단
            cut = PART_CHARS
        out.append(rest[:cut])
        rest = rest[cut:]
    out.append(rest)
    return [piece for piece in out if piece.strip()]


def receipt(program_id: str, n: int, text: str) -> str:
    """조각 확인표 — 그 조각의 글자를 받아야만 알 수 있는 값."""
    return hashlib.sha256(f"{program_id}\n{n}\n{text}".encode("utf-8")).hexdigest()[:10]


def parts(program_id: str, text: str) -> list[dict[str, Any]]:
    """[{"n": 1, "receipt": "…", "text": "…"}, …] — n 은 1부터."""
    return [
        {"n": n, "receipt": receipt(program_id, n, piece), "text": piece}
        for n, piece in enumerate(split(text), 1)
    ]


def info(text: str, meta: list[dict[str, Any]] | None) -> dict[str, Any]:
    """원문 요약 — 글자 수·조각 수·파일별 읽은 결과·상한에 걸렸는지."""
    files: list[dict[str, Any]] = []
    truncated = False
    for item in meta or []:
        if not isinstance(item, dict):
            continue
        # 옛 meta 에는 ok 칸이 없다 — warning 이 없으면 읽은 파일이다
        entry: dict[str, Any] = {
            "name": str(item.get("name") or ""),
            "chars": int(item.get("chars") or 0),
            "ok": bool(item.get("ok", not item.get("warning"))),
        }
        if item.get("warning"):
            entry["warning"] = str(item["warning"])
        files.append(entry)
        truncated = truncated or bool(item.get("truncated"))
    return {"chars": len(text or ""), "parts": len(split(text)), "files": files, "truncated": truncated}


def is_full(row: dict[str, Any]) -> bool:
    """전문이 채워진 글인가 — 첨부가 없거나, attachment_meta 의 모든 항목이 full=true.

    옛 한도(8,000자·파일 2개)로 읽은 글, 아직 첨부를 못 읽은 글(meta 없음), 리필이 다시 시도 중인 글(tries)은
    False — source-refill 이 채운다.
    """
    if not row.get("attachments"):
        return True
    meta = row.get("attachment_meta") or []
    return bool(meta) and all(isinstance(item, dict) and item.get("full") is True for item in meta)
