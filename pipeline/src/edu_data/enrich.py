"""첨부 파일 내려받기·텍스트 추출 — 수집한 글에 `attachment_text` 를 붙인다.

교육청 게시판 첨부는 HWPX·HWP·PDF 가 대부분이고 몇 MB 짜리 지침서도 흔하다. 가드:

  * 글당 파일 수(max_files, 기본 2개) · 파일당 용량(max_file_bytes, 기본 12MB)
  * 파일당 타임아웃(timeout, 기본 30초) · 전체 시간 예산(budget_seconds, 기본 240초)
  * 저장 글자수(max_chars, 기본 8,000자)
  * 실무 절차 텍스트(practice_chars, 기본 40,000자까지 훑어 practice_max 3,000자만 저장)
  * 디스크 캐시(cache_dir) — 같은 파일을 다시 받지 않는다

실패는 예외가 아니라 meta 의 warning 으로 남긴다 — 한 글의 첨부가 깨져도
수집 전체가 멈추지 않아야 한다.

## 왜 practice_text 가 따로 있나

교육청 지침은 절차를 문서 **뒤쪽** 표에 ①②③·⇨ 로 적는 경우가 많다. 충북 2026 맞춤형복지
운영계획(18,065자)은 8,000자 상한에서 잘려 결재선·청구 절차가 통째로 사라졌다. 그래서 첨부 전문을
40,000자까지 훑어 **절차 표시 주변만** 잘라 `practice_text` 로 따로 담는다(첫 8,000자를 늘리는 대신).
"""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from . import attachments
from .models import MAX_ATTACHMENT_CHARS, MAX_PRACTICE_CHARS, NormalizedProgram

USER_AGENT = attachments.USER_AGENT


@dataclass
class AttachConfig:
    max_files: int = 2
    max_file_bytes: int = 12_000_000
    max_chars: int = MAX_ATTACHMENT_CHARS
    # practice_text 를 만들기 위해 첨부에서 훑는 최대 글자수 · 저장 상한
    practice_chars: int = 40_000
    practice_max: int = MAX_PRACTICE_CHARS
    timeout: float = 30
    budget_seconds: float = 240
    cache_dir: Path | None = None


@dataclass
class EnrichStats:
    programs: int = 0
    tried: int = 0
    ok: int = 0
    failed: int = 0
    skipped: int = 0
    chars: int = 0
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "programs": self.programs,
            "tried": self.tried,
            "ok": self.ok,
            "failed": self.failed,
            "skipped": self.skipped,
            "chars": self.chars,
        }


def enrich(
    programs: Iterable[NormalizedProgram],
    *,
    config: AttachConfig | None = None,
    limit: int = 0,
    only_missing: bool = True,
    progress=None,
) -> EnrichStats:
    """글 목록에 첨부 본문 텍스트를 채운다. limit=0 이면 조건에 맞는 전부."""
    config = config or AttachConfig()
    stats = EnrichStats()
    started = time.monotonic()
    for program in programs:
        stats.programs += 1
        if not program.attachments:
            stats.skipped += 1
            continue
        # 실무 절차(practice_text)까지 채워져 있어야 "이미 한 글" 이다 — 2026-11-30 이전 수집분은
        # attachment_text 만 있어서, 이 조건이 없으면 다시 돌려도 practice_text 가 비어 있게 된다.
        if only_missing and (program.attachment_text or "").strip() and (program.practice_text or "").strip():
            stats.skipped += 1
            continue
        if limit and stats.tried >= limit:
            stats.skipped += 1
            continue
        if time.monotonic() - started > config.budget_seconds:
            stats.skipped += 1
            stats.warnings.append(f"시간 예산({config.budget_seconds:.0f}초)을 넘어 남은 첨부는 건너뛰었습니다.")
            continue
        stats.tried += 1
        texts: list[str] = []
        practices: list[str] = []
        metas: list[dict] = []
        for attachment in program.attachments[: config.max_files]:
            meta = _one(program, attachment, config)
            text = meta.pop("_text", "")
            practice = meta.pop("_practice", "")
            metas.append(meta)
            if text:
                texts.append(f"[{meta.get('name', '첨부')}]\n{text}")
            if practice:
                practices.append(f"[{meta.get('name', '첨부')}]\n{practice}")
            if progress:
                progress(program, meta)
        program.attachment_meta = metas
        if practices:
            joined_practice = "\n\n".join(practices)
            if len(joined_practice) > config.practice_max:
                joined_practice = joined_practice[: config.practice_max].rstrip() + "…"
            program.practice_text = joined_practice
        if texts:
            joined = "\n\n".join(texts)
            if len(joined) > config.max_chars:
                joined = joined[: config.max_chars].rstrip() + "…"
            program.attachment_text = joined
            stats.ok += 1
            stats.chars += len(joined)
        else:
            stats.failed += 1
    return stats


def _one(program: NormalizedProgram, attachment: dict[str, str], config: AttachConfig) -> dict:
    name = (attachment.get("name") or "").strip()
    url = (attachment.get("url") or "").strip()
    meta: dict[str, object] = {"name": name, "url": url}
    if not url:
        meta["warning"] = "첨부 URL 이 없습니다."
        return meta

    data, resolved, warning = _download(program, attachment, config)
    if data is None:
        meta["warning"] = warning or "내려받지 못했습니다."
        return meta

    meta["bytes"] = len(data)
    # 한 번만 추출하고, 긴 쪽(practice_chars)까지 받아 둔 뒤 본문은 max_chars 로 자른다
    extraction = attachments.extract_text(
        name or resolved, data, max_chars=max(config.max_chars, config.practice_chars)
    )
    meta["kind"] = attachments.kind_of(name or resolved, data)
    meta["method"] = extraction.method
    meta["chars"] = len(extraction.text)
    meta["tables"] = extraction.tables
    if extraction.warnings:
        meta["warnings"] = extraction.warnings[:4]
    if extraction.ok:
        # 본문은 attachment_text 로 모으고 meta 에는 남기지 않는다
        meta["_text"] = extraction.text[: config.max_chars].rstrip()
        meta["_practice"] = practice_slice(extraction.text, max_chars=config.practice_max)
    else:
        meta["warning"] = extraction.warnings[0] if extraction.warnings else "텍스트를 찾지 못했습니다."
    return meta


def _download(program: NormalizedProgram, attachment: dict[str, str], config: AttachConfig) -> tuple[bytes | None, str, str | None]:
    url = attachment["url"]
    cached = _cache_path(program, attachment, config.cache_dir)
    if cached and cached.exists() and 0 < cached.stat().st_size <= config.max_file_bytes:
        return cached.read_bytes(), url, None
    try:
        downloaded = attachments.fetch_attachment(
            url,
            max_bytes=config.max_file_bytes,
            timeout=config.timeout,
            referer=program.url or None,
        )
    except attachments.AttachmentError as error:
        return None, url, str(error)
    if cached:
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(downloaded.data)
    return downloaded.data, downloaded.url, None


def _cache_path(program: NormalizedProgram, attachment: dict[str, str], cache_dir: Path | None) -> Path | None:
    if not cache_dir:
        return None
    key = attachment.get("url") or attachment.get("name", "file")
    digest = hashlib.sha1(f"{program.id}|{key}".encode("utf-8")).hexdigest()[:16]
    suffix = Path(attachment.get("name") or "file").suffix or ".bin"
    return Path(cache_dir) / f"{program.source}_{program.source_id}_{digest}{suffix}"


# ── 실무 절차(practice_text) ────────────────────────────────
# 절차 표시. ①~⑳ 은 표 행 안에 `|` 로 붙어 와도 이 기준으로 쪼갤 수 있고, ⇨·→ 는 흐름 행이다.
_FLOW = re.compile(r"[\u2460-\u2473]|\u21e8|\u2192|=>")
# 라벨. 지면의 `처리절차` 같은 절 제목이다. `구 분` 은 거의 모든 표 머리에 있어 절차가 아니라 뺀다.
_LABELS = (
    "추진절차", "처리절차", "신청절차", "업무절차", "처리흐름", "세부추진",
    "결재", "제출처", "신청 및 배정", "복지점수 청구",
    "신청 및 승인", "검토 및 승인", "지급 절차", "청구 절차", "처리 단계",
)
# Ⅲ·Ⅳ·제3장 같은 목차 제목 뒤에 절차 낱말이 오는 줄 — 지침형 자료의 모양
_SECTION = re.compile(
    r"(?:(?:\u2160|\u2161|\u2162|\u2163|\u2164|\u2165|\u2166|\u2167|\u2168|\u2169)[.\s·]{0,3}|제\s*\d+\s*[장절][.\s]{0,3})"
    r"[^\n]{0,24}?(?:절차|승인|청구|지급|검토|심사|신청|처리)"
)


def _merge_spans(spans: list[tuple[int, int]], body: str, max_chars: int) -> str:
    """(시작, 끝) 구간들을 겹치는 것끼리 합쳐 문서 순서대로 max_chars 까지 이어 붙인다."""
    spans = sorted((max(0, start), min(len(body), end)) for start, end in spans)
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    pieces: list[str] = []
    total = 0
    for start, end in merged:
        piece = body[start:end].strip()
        if not piece:
            continue
        room = max_chars - total
        if room <= 0:
            break
        if len(piece) > room:
            piece = piece[:room].rstrip()
        pieces.append(piece)
        total += len(piece) + 3  # 구간 사이의 "\n…\n"
    return "\n…\n".join(pieces)[:max_chars]


def practice_slice(text: str, *, window: int = 600, max_chars: int = MAX_PRACTICE_CHARS) -> str:
    """첨부 전문에서 절차 표시(①~⑳·⇨·라벨) 주변 ±window 자만 이어 붙인다.

    본문 전체를 저장하지 않고 절차가 적힌 곳만 남긴다 — 8,000자 상한 밖의 결재선·청구 절차를 살리기 위함.

    **①~⑳·⇨·→ 가 하나라도 있으면 그것만 쓴다.** 라벨까지 같이 보면 목차·표 머리의 `구 분`·`복지점수 청구` 가
    앞에서 예산을 다 먹어, 18,065자짜리 충북 운영계획의 결재선(7,152자 지점)이 통째로 빠졌다(2026-12-01 확인).
    절차 표시가 하나도 없을 때만 라벨 주변으로 내려간다.
    """
    body = text or ""
    if not body:
        return ""
    flow = [(match.start() - window, match.end() + window) for match in _FLOW.finditer(body)]
    if flow:
        return _merge_spans(flow, body, max_chars)
    labels: list[tuple[int, int]] = []
    for label in _LABELS:
        for match in re.finditer(re.escape(label), body):
            labels.append((match.start() - window, match.end() + window))
    # 라벨이 없어도 Ⅲ·Ⅳ 목차 아래에 절차가 적힌 지침이 있다 — 그 제목 주변도 담는다
    for match in _SECTION.finditer(body):
        labels.append((match.start() - window, match.end() + window * 2))
    if not labels:
        return ""
    return _merge_spans(labels, body, max_chars)

