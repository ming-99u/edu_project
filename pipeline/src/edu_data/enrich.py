"""첨부 파일 내려받기·텍스트 추출 — 수집한 글에 `attachment_text` 를 붙인다.

교육청 게시판 첨부는 HWPX·HWP·PDF 가 대부분이고 몇 MB 짜리 지침서도 흔하다.
읽을 수 있는 첨부는 **전부** 읽어 자르지 않고 담는다(전문 — AI 가 조각으로 나눠 끝까지 읽는다, source.py).
남은 것은 폭주 방지 가드뿐이다:

  * 글당 파일 수(max_files, MAX_FILES 12개) · 파일당 용량(max_file_bytes, 기본 12MB)
  * 파일당 글자수(attachments.MAX_TEXT_CHARS 300,000자) · 합친 글자수(max_chars, MAX_ATTACHMENT_CHARS 600,000자)
    — 걸리면 그 파일 meta 에 `truncated: true`
  * 파일당 타임아웃(timeout, 기본 30초) · 전체 시간 예산(budget_seconds, 기본 240초)
  * 실무 절차 텍스트(practice_chars, 기본 40,000자까지 훑어 practice_max 6,000자만 저장)
  * 디스크 캐시(cache_dir) — 같은 파일을 다시 받지 않는다

읽기를 마친 파일의 meta 에는 `full: true` 가 붙는다(못 읽은 파일도 `ok: false` + warning 과 함께).
시간 예산에 걸려 건너뛴 글은 meta 가 그대로라 전문이 아닌 글로 남고(source.is_full), 다음 수집이나
`source-refill` 이 채운다.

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

# 글 하나에서 읽는 첨부 파일 수 상한
MAX_FILES = 12


@dataclass
class AttachConfig:
    max_files: int = MAX_FILES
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
        read: set[str] = set()  # 이미 읽은 문서(확장자 뺀 이름) — 같은 문서의 hwp·pdf 는 하나만 읽는다
        used = 0
        for attachment in program.attachments:
            if len(metas) >= config.max_files:
                break
            name = (attachment.get("name") or "").strip()
            stem = name.rpartition(".")[0] or name
            if stem and stem in read:
                continue
            meta = _one(program, attachment, config)
            text = meta.pop("_text", "")
            practice = meta.pop("_practice", "")
            metas.append(meta)
            if text:
                read.add(stem)  # 앞의 것이 실패면 여기 안 들어와 같은 이름의 다음 파일을 읽는다
                texts.append(f"[{meta.get('name', '첨부')}]\n{text}")
                used += len(texts[-1]) + (2 if len(texts) > 1 else 0)
                if used > config.max_chars:
                    meta["truncated"] = True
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
    # full — 옛 한도(8,000자·파일 2개)가 아닌 전문 방식으로 처리했다는 표시. 못 읽은 파일도 처리는 끝난 것이다.
    meta: dict[str, object] = {"name": name, "url": url, "full": True, "ok": False}
    if not url:
        meta["warning"] = "첨부 URL 이 없습니다."
        return meta

    data, resolved, warning = _download(program, attachment, config)
    if data is None:
        meta["warning"] = warning or "내려받지 못했습니다."
        return meta

    meta["bytes"] = len(data)
    # 한 번만 추출한다 — 본문은 자르지 않는다(파일당 상한 attachments.MAX_TEXT_CHARS 만)
    extraction = attachments.extract_text(name or resolved, data)
    meta["kind"] = attachments.kind_of(name or resolved, data)
    meta["method"] = extraction.method
    meta["chars"] = len(extraction.text)
    meta["tables"] = extraction.tables
    if extraction.warnings:
        meta["warnings"] = extraction.warnings[:4]
    if extraction.truncated:
        meta["truncated"] = True
    if extraction.ok:
        meta["ok"] = True
        # 본문은 attachment_text 로 모으고 meta 에는 남기지 않는다
        meta["_text"] = extraction.text.rstrip()
        # 절차 표시는 예전과 같은 범위(앞 practice_chars)에서만 찾는다 — 규칙 초안이 달라지지 않게
        head = extraction.text
        if len(head) > config.practice_chars:
            head = head[: config.practice_chars].rstrip() + "…"
        meta["_practice"] = practice_slice(head, max_chars=config.practice_max)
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


# 절차라고 밝히는 섹션 제목 — ①~⑳·⇨ 가 여러 곳에 흩어진 긴 지침에서 이 제목 주변이 실제 절차다
_STRONG = (
    "업무처리 절차", "업무처리절차", "업무 처리 절차", "추진절차", "추진 절차",
    "처리절차", "신청절차", "신청 및 승인", "검토 및 승인", "신청 및 배정",
    "지급 절차", "지급절차", "청구 절차", "청구절차", "처리 단계", "처리흐름",
)
# 목차 줄 표식 — `Ⅰ. 복무 관리 개요 ········· 3` 처럼 점선과 쪽번호가 붙는다.
# 긴 지침 PDF 의 앞부분 목차는 ①·라벨을 다 품고 있어, 목차 구간을 절차로 담으면 정작 본문 절차가 밀려난다.
_TOC_MARK = re.compile(r"[·．.\u2026]{5,}")
_PAGE_TAIL = re.compile(r"[·．.\u2026Ā-ſ\s]{2,}\d{1,3}\s*$")


def _is_toc_span(piece: str) -> bool:
    """이 구간이 목차인가 — 점선 줄이 여럿이거나, 줄 대부분이 `… 12` 로 끝나면 목차다."""
    lines = [line for line in piece.splitlines() if line.strip()]
    if not lines:
        return True
    dotted = sum(1 for line in lines if _TOC_MARK.search(line))
    paged = sum(1 for line in lines if _PAGE_TAIL.search(line))
    return dotted >= 2 or paged * 10 >= len(lines) * 4


def _line_span(body: str, start: int, window: int, *, back: int = 0) -> tuple[int, int]:
    """글자 위치를 가까운 줄 경계로 넓힌다 — 단계 이름이 줄 중간에서 잘리지 않게.

    줄은 가까울 때만 쓴다. 줄바꿈이 수천 자 떨어져 있으면(긴 한 줄짜리 PDF) 그 줄 전체를 잡아
    예산을 다 먹는다 — 그때는 지금 위치에서 window 만큼만 넓힌다.
    """
    left = max(0, start - (back or window))
    line_start = body.rfind("\n", 0, start) + 1
    if line_start >= left and start - line_start <= 120:
        left = line_start
    right = min(len(body), start + window)
    newline = body.find("\n", right)
    if newline >= 0 and newline - right <= 200:
        right = newline
    return left, right


def _runs(marks: list[int], body: str, *, window: int, gap: int = 1_500, least: int = 2) -> list[tuple[int, int]]:
    """표식이 가까이 몰린 구간을 하나로 묶는다 — ①이 문서 전체에 흩어져 있으면 절차 묶음이 아니다."""
    out: list[tuple[int, int]] = []
    group: list[int] = []
    for mark in marks:
        if group and mark - group[-1] > gap:
            if len(group) >= least:
                out.append((group[0], group[-1]))
            group = []
        group.append(mark)
    if len(group) >= least:
        out.append((group[0], group[-1]))
    return [(_line_span(body, start, window, back=300)[0], _line_span(body, end, window * 2)[1]) for start, end in out]


def practice_slice(text: str, *, window: int = 600, max_chars: int = MAX_PRACTICE_CHARS) -> str:
    """첨부 전문에서 절차가 적힌 구간만 골라 이어 붙인다.

    본문 전체를 저장하지 않고 절차가 적힌 곳만 남긴다 — 8,000자 상한 밖의 결재선·청구 절차를 살리기 위함.

    구간마다 점수를 매기고 **점수 높은 곳부터** 예산을 쓴다. 예전에는 ①~⑳·⇨ 를 만나면 그것만 문서 순서대로
    담아서, 긴 지침의 앞쪽 목차·설명에 있는 ①이 예산을 다 먹고 정작 `청구 절차`·`신청 및 승인` 본문이
    빠졌다(2026-12-06: 경기 기간제 맞춤형복지 기준·제주 유연근무제·경기 급여 매뉴얼이 confidence none).

      * 4점 — `청구 절차`·`신청 및 승인` 처럼 절차라고 밝힌 제목
      * 3점 — ⇨·⇩ 로 이어진 처리 흐름
      * 2점 — ①~⑳ 이 몰려 있는 구간, `1) 2) 3)` 번호 목록
      * 1점 — 결재·제출처·세부추진 같은 보조 라벨, Ⅲ·Ⅳ 목차 제목

    목차 구간(점선·쪽번호)은 버린다. 표식이 하나도 없으면 빈 문자열 — 절차가 없는 글에 절차를 만들지 않는다.
    """
    body = text or ""
    if not body:
        return ""
    scored: list[tuple[int, int, int]] = []  # (점수, 시작, 끝)

    def add(score: int, start: int, end: int) -> None:
        scored.append((score, max(0, start), min(len(body), end)))

    for label in _STRONG:
        for match in re.finditer(re.escape(label), body):
            start, end = _line_span(body, match.start(), window, back=120)
            add(4, start, min(len(body), match.end() + window))
    for match in re.finditer(r"[\u21e9\u2b07\u2193\u21e8]", body):
        start = _line_span(body, match.start(), window, back=window)[0]
        add(3, start, match.end() + window)
    numbered = [m.start() for m in re.finditer(r"[\u2460-\u2473]", body)]
    for start, end in _runs(numbered, body, window=window):
        add(2, start, end)
    paren = [m.start() for m in re.finditer(r"(?m)^\s*(?:\d{1,2}[)\ufe0f]\s|\d{1,2}\.\s*)\S", body)]
    for start, end in _runs(paren, body, window=window, least=3):
        add(2, start, end)
    for label in _LABELS:
        for match in re.finditer(re.escape(label), body):
            start = _line_span(body, match.start(), window, back=window)[0]
            add(1, start, match.end() + window)
    for match in _SECTION.finditer(body):
        start = _line_span(body, match.start(), window, back=window)[0]
        add(1, start, match.end() + window * 2)
    if not scored:
        return ""

    # 겹치는 구간은 한 번만 — 점수가 높은 구간을 먼저 고르고, 그와 겹치는 낮은 구간은 버린다.
    # (구간을 미리 합치면 창이 촘촘한 긴 문서에서 0~끝까지 한 덩어리가 돼, 예산이 앞부분에 다 쓰인다 —
    #  2026-12-06 경기 기간제 맞춤형복지 기준 39,056자에서 `청구 절차`(14,691자 지점)가 통째로 빠졌다)
    chosen: list[tuple[int, int]] = []
    total = 0
    for score, start, end in sorted(scored, key=lambda item: (-item[0], item[1])):
        if any(start < done_end and done_start < end for done_start, done_end in chosen):
            continue
        if _is_toc_span(body[start:end]):
            continue
        room = max_chars - total
        if room <= 3:
            break
        piece = body[start:end].strip()
        if len(piece) > room:
            if room < 400:
                continue
            piece = piece[:room].rstrip()
            cut = piece.rfind("\n")
            if cut > 200:
                piece = piece[:cut].rstrip()
            end = start + len(piece)
        if not piece:
            continue
        chosen.append((start, end))
        total += len(piece) + 3
    if not chosen:
        return ""
    chosen.sort()
    return "\n…\n".join(body[start:end].strip() for start, end in chosen)[:max_chars]

