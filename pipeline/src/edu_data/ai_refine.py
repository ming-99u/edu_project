"""AI 2차 가공 — 피클(대기열 JSON)과 Claude(MCP)가 **같이 쓰는 한 곳**.

  queue(db)           가공할 글 + 규칙 + 초안   → 피클: `ai-export` 가 파일로 / Claude: MCP `refine_next`
  apply(db, payload)  AI 가 쓴 해설 검사·반영·공개 ← 피클: `ai-apply` 가 파일에서 / Claude: MCP `refine_save`

두 경로는 이 두 함수만 부른다. 고를 글·규칙·검사·공개 조건을 고칠 때는 **여기만** 고치면 양쪽이 같이 바뀐다
(cli.py·mcp_server.py 에 가공 판단을 넣지 않는다 — tests/test_ai_refine.py 가 지킨다).

새 글은 수집 때 status='pending'(화면에 안 나온다)으로 들어가고, AI 가 쓴 해설이 공개 검사(quality)를
통과해야 'published' 가 된다. 규칙으로 만든 해설(refine.py)은 AI 가 읽는 초안(draft)이다.
"""

from __future__ import annotations

import datetime as dt
import urllib.parse
from typing import Any

from . import config, indexnow, pipeline, quality, refine
from .pipeline import AI, PENDING_STATUS, SKIPPED_STATUS

QUEUE_SCHEMA = "edu-data/refine-queue@1"
READY_SCHEMA = "edu-data/refined-ready@1"
VISIBLE = ("published", "draft")
# AI 가공 대기열에 올릴 최소 첨부 본문 길이.
#   goegn_help:1413770·1413768(2026-12-08) 은 첨부에서 글자를 하나도 읽지 못한 글이라
#   AI 가 쓸 재료가 없다. 그대로 올리면 하루 두 칸이 빈 채로 날아가고, 쓴 글도 공개 검사를 못 넘는다.
MIN_QUEUE_ATTACHMENT_CHARS = 50

# AI 가 쓰는 칸. 그 밖의 칸(서식 링크 forms·출처 sources·글 유형 doc_type …)은 초안 값을 그대로 둔다.
AI_KEYS = ("headline", "quick", "checklist", "documents", "mistakes", "faq", "attachment_summary", "practice")

SPEC = """\
글마다 아래 모양으로 돌려준다. id·content_hash 는 받은 값을 그대로 단다(그사이 원문이 바뀐 글을 덮어쓰지 않게).

  {"id": "...", "content_hash": "...", "summary": "(선택) 목록 카드에 나가는 2~3문장 요약",
   "guide": {
     "headline": "한 줄 요약 — 120자 이내, HTML·마크다운 없이",
     "quick": {"who": "누가", "amount": "얼마", "when": "언제", "where": "어디서"},   // 원문에 없는 칸은 뺀다
     "checklist": ["대상 확인 질문 …"],        // 최대 5
     "documents": ["준비서류 …"],              // 최대 10
     "mistakes": ["놓치기 쉬운 점 …"],          // 최대 5
     "faq": [{"q": "…", "a": "…"}],
     "attachment_summary": "첨부 핵심 요약 400자 이내",
     "practice": {"approvalPath": "school|office|system|mixed|unknown", "approvalNote": "…",
                  "steps": [{"n": 1, "actor": "신청자", "action": "…", "system": "NEIS", "note": "…"}],
                  "docs": [{"name": "…", "form": "붙임3", "when": "항상"}],
                  "basis": [{"quote": "원문 문장 그대로", "from": "어느 첨부"}], "confidence": "high|low"}
   }}

- guide 에는 위 칸만 쓴다. 안 쓴 칸은 초안(draft) 값이 그대로 남는다.
- 원문(attachment_text·첨부 파일·url)에 없는 값은 만들지 않는다 — 없는 절차·메뉴 경로·서류 이름을 지어내지 않는다.
- 올리지 않을 글(교직원에게 쓸모없는 글·원문을 읽을 수 없는 글)은 items 대신
  skipped 에 {"id", "content_hash", "reason"} 으로 보낸다.
- 검사(headline·quick 칸 수·길이·HTML 금지)는 규칙 가공과 같은 quality.check 다. 못 미치면 반영되지 않고
  결과의 rejected 에 이유가 남는다.
"""


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


# ── 무엇을 가공할지 ─────────────────────────────────────────
def reason(state: dict[str, Any], *, today: dt.date | None = None) -> str | None:
    """이 글이 AI 가공 대기인 이유 — new(새 글) · changed(AI 가 쓴 뒤 원문이 바뀜) · upgrade(규칙 해설만 있는 공개 글)."""
    status = str(state.get("status") or "")
    if status == PENDING_STATUS:
        # 이미 마감된 글은 공개할 일이 없다
        return None if pipeline.is_expired_end(state.get("apply_end"), today=today) else "new"
    if status not in VISIBLE:
        return None
    if state.get("refined_by") != AI:
        return "upgrade"
    same = str(state.get("ai_content_hash") or "") == str(state.get("content_hash") or "") and str(
        state.get("ai_attachment_hash") or ""
    ) == str(state.get("attachment_hash") or "")
    return None if same else "changed"


_ORDER = {"new": 0, "changed": 1, "upgrade": 2}


def pick(states: list[dict[str, Any]], limit: int, *, today: dt.date | None = None) -> list[tuple[dict[str, Any], str]]:
    """새 글 → 원문이 바뀐 글 → 기존 공개 글 순서, 그 안에서는 조회수 많은 것부터."""
    found = [(state, why) for state in states if (why := reason(state, today=today))]
    found.sort(key=lambda pair: (_ORDER[pair[1]], -int(pair[0].get("views") or 0), str(pair[0].get("id"))))
    return found[:limit] if limit else found


def queue_item(row: dict[str, Any], why: str) -> dict[str, Any]:
    draft = {key: value for key, value in dict(row.get("guide") or {}).items() if key != "quality"}
    return {
        "id": row.get("id"),
        "content_hash": row.get("content_hash") or "",
        "reason": why,
        "name": row.get("name") or "",
        "title_raw": (row.get("extra") or {}).get("title_raw") or "",
        "url": row.get("url") or "",
        "category": row.get("category") or "",
        "region": row.get("region") or "",
        "provider": row.get("provider_name") or "",
        "posted_at": row.get("posted_at") or "",
        "apply_start": row.get("apply_start") or "",
        "apply_end": row.get("apply_end") or "",
        "summary": row.get("summary") or "",
        "attachment_text": row.get("attachment_text") or "",
        "attachments": row.get("attachments") or [],
        "draft": draft,
    }


def queue(db: Any, *, limit: int = 20, today: dt.date | None = None) -> dict[str, Any]:
    """AI 가 가공할 글 묶음. 규칙(edu_refine_rules 현재 행)은 부를 때마다 새로 읽는다.

    첨부 본문이 50자 미만인 글은 올리지 않는다 — 원문이 없는 글은 AI 가 쓸 것이 없다(2026-12-08).
    대신 그 뒤 순번의 글을 당겨 채운다. 걸러 낸 수는 counts.short 에 남긴다.
    """
    found = pick(db.program_states(), 0, today=today)
    # 빈 첨부 글을 빼도 limit 을 채울 수 있게 앞에서 넉넉히 가져온다
    window = found[: limit * 3 + 10] if limit else found
    rows = {str(row.get("id")): row for row in db.programs_by_ids([str(state["id"]) for state, _ in window])}
    chosen: list[tuple[dict[str, Any], str]] = []
    short: list[str] = []
    for state, why in window:
        row = rows.get(str(state["id"]))
        if row is not None:
            chars = len(str(row.get("attachment_text") or "").strip())
            if chars < MIN_QUEUE_ATTACHMENT_CHARS:
                short.append(str(state["id"]))
                continue
        if limit and len(chosen) >= limit:
            break
        chosen.append((state, why))
    current = db.refine_rules() or {}
    counts = {key: sum(1 for _, why in found if why == key) for key in _ORDER}
    return {
        "schema": QUEUE_SCHEMA,
        "generated_at": _now().isoformat(timespec="seconds"),
        "counts": {"exported": len(chosen), **counts, "short": len(short)},
        "rules": {"version": str(current.get("version") or ""), "text": str(current.get("body") or "")},
        "spec": SPEC,
        "items": [queue_item(rows[str(state["id"])], why) for state, why in chosen if str(state["id"]) in rows],
    }


# ── 받은 해설 검사 ──────────────────────────────────────────
def build_guide(item: dict[str, Any], row: dict[str, Any], *, now: dt.datetime | None = None) -> tuple[dict[str, Any], list[str]]:
    """AI 가 쓴 칸을 초안 위에 얹고, 규칙 가공과 같은 공개 검사를 돌린다 → (guide, 문제 목록)."""
    written = item.get("guide")
    if not isinstance(written, dict) or not written:
        return {}, ["guide 가 없음"]
    unknown = sorted(set(written) - set(AI_KEYS))
    if unknown:
        return {}, [f"AI 가 쓰지 않는 칸: {', '.join(unknown)}"]
    base = dict(row.get("guide") or {})
    guide = {**base, **written}
    if "practice" in written:
        practice = refine._normalize_practice(written["practice"])
        if practice is None:
            return {}, ["practice 모양이 맞지 않음(steps·approvalNote 중 하나는 있어야 함)"]
        guide["practice"] = practice
    guide.update(
        refined_by=AI,
        refined_at=(now or _now()).isoformat(timespec="seconds"),
        content_hash=row.get("content_hash") or "",
        attachment_hash=row.get("attachment_hash") or "",
        version=refine.GUIDE_VERSION,
    )
    chars = int((base.get("quality") or {}).get("attachment_chars") or len(str(row.get("attachment_text") or "")))
    quality.annotate(guide, attachment_chars=chars)
    if quality.publishable(guide):
        return guide, []
    return guide, list(guide["quality"].get("problems") or ["공개 검사를 통과하지 못함"])


# ── 반영·공개 ───────────────────────────────────────────────
def apply(db: Any, payload: dict[str, Any], *, dry_run: bool = False, now: dt.datetime | None = None) -> dict[str, Any]:
    """AI 가 쓴 결과를 반영한다. 건마다 DB 를 다시 읽어, 원문 지문이 그대로인 글만 쓴다(먼저 쓴 쪽이 이긴다)."""
    items = [item for item in payload.get("items") or [] if isinstance(item, dict)]
    skips = [item for item in payload.get("skipped") or [] if isinstance(item, dict)]
    ids = [str(item.get("id") or "") for item in items + skips if item.get("id")]
    rows = {str(row.get("id")): row for row in db.programs_by_ids(ids)} if ids else {}
    report: dict[str, list[Any]] = {
        "applied": [], "published": [], "stale": [], "missing": [], "rejected": [], "skipped": [], "errors": [],
    }
    published_rows: list[dict[str, Any]] = []

    def current(item: dict[str, Any]) -> dict[str, Any] | None:
        program_id = str(item.get("id") or "")
        row = rows.get(program_id)
        if row is None:
            report["missing"].append(program_id)
        elif not item.get("content_hash") or str(item["content_hash"]) != str(row.get("content_hash") or ""):
            report["stale"].append(program_id)
        else:
            return row
        return None

    for item in items:
        row = current(item)
        if row is None:
            continue
        program_id = str(row["id"])
        guide, problems = build_guide(item, row, now=now)
        if problems:
            report["rejected"].append({"id": program_id, "problems": problems})
            continue
        if dry_run:
            report["applied"].append(program_id)
            continue
        try:
            result = db.apply_refined(pipeline.refined_payload({**row, **refine.columns_from_guide(guide)}))
            if result != "applied":
                report["stale" if result == "stale" else "missing"].append(program_id)
                continue
            fields: dict[str, Any] = {}
            summary = str(item.get("summary") or "").strip()
            if summary:
                fields["summary"] = summary[:300]
            if row.get("status") == PENDING_STATUS:
                fields["status"] = "published"
            if fields and not db.patch_program(program_id, fields, content_hash=str(row["content_hash"])):
                report["stale"].append(program_id)
                continue
        except Exception as error:  # noqa: BLE001 - 한 건이 실패해도 나머지는 반영한다
            report["errors"].append({"id": program_id, "error": f"{type(error).__name__}: {error}"})
            continue
        report["applied"].append(program_id)
        if fields.get("status") == "published":
            report["published"].append(program_id)
            published_rows.append(row)

    for item in skips:
        row = current(item)
        if row is None:
            continue
        program_id = str(row["id"])
        if row.get("status") != PENDING_STATUS:
            # 이미 공개된 글은 스킵으로 내리지 않는다(마감·은퇴 정리가 맡는다)
            report["rejected"].append({"id": program_id, "problems": ["공개된 글은 skipped 로 내릴 수 없음"]})
            continue
        try:
            if dry_run or db.patch_program(program_id, {"status": SKIPPED_STATUS}, content_hash=str(row["content_hash"])):
                report["skipped"].append({"id": program_id, "reason": str(item.get("reason") or "")})
            else:
                report["stale"].append(program_id)
        except Exception as error:  # noqa: BLE001
            report["errors"].append({"id": program_id, "error": f"{type(error).__name__}: {error}"})

    result: dict[str, Any] = {
        "schema": READY_SCHEMA,
        "applied_at": (now or _now()).isoformat(timespec="seconds"),
        "dry_run": dry_run,
        "counts": {key: len(value) for key, value in report.items()},
        **report,
    }
    if published_rows and not dry_run:
        result["indexnow"] = _notify(published_rows)
    return result


def _notify(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """새로 공개한 주소를 검색 엔진에 알린다 — 열쇠가 없거나 실패해도 반영 결과는 그대로다(출력하지 않는다)."""
    key = config.get("INDEXNOW_KEY")
    if not key:
        return {"submitted": 0, "error": "no key"}
    site = (config.get("SITE_URL") or config.get("NEXT_PUBLIC_URL") or "https://edu.mmooaa.com").rstrip("/")
    try:
        return indexnow.submit(
            indexnow.program_urls(rows, site),
            host=urllib.parse.urlsplit(site).netloc,
            key=key,
            key_location=f"{site}/{key}.txt",
        )
    except Exception as error:  # noqa: BLE001
        return {"submitted": 0, "error": type(error).__name__}
