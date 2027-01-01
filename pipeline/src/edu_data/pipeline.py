"""2차 가공 파이프라인 — 수집 → 대기열 → 가공 → 반영.

  collect        게시판 목록·상세·첨부 → web/data/programs.json (또는 --out)
  export-pending 대기열 뽑기 → pending_refine.json (DB 의 edu_refine_queue 또는 로컬 스냅샷)
  refine         규칙 기반 2차 가공 → refined.json (요약·대상·기간·서류·서식) — AI 가 읽는 초안
  apply-refined  Supabase edu_upsert_program + edu_apply_refined → refined_at 갱신 (새 글은 status='pending')
  ai-export / ai-apply · MCP refine_next / refine_save  AI 2차 가공 — 통과한 글만 공개 (ai_refine.py)

모든 단계가 멱등이다: 같은 입력을 다시 넣으면 같은 결과가 되고, 글 원문(content_hash)이나
첨부(attachment_hash)가 바뀌었을 때만 해설을 다시 만든다.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any, Callable, Iterable

from . import cancel, enrich, normalize, plain, quality, refine, source
from .models import NormalizedProgram, rule_text
from .supabase import Supabase

QUEUE_VERSION = 1

# 날짜는 한국 시간 기준 — Actions(UTC 러너)에서 돌아도 사이트·사용자가 보는 날과 같게
KST = dt.timezone(dt.timedelta(hours=9))


# ── 날짜 기준 ───────────────────────────────────────────────
def today_kst() -> dt.date:
    """오늘(KST). 마감 판단 기준을 실행 환경 시간대와 무관하게 고정한다."""
    return dt.datetime.now(KST).date()


def is_expired_end(apply_end: str | None, deadline: str | None = None, *, today: dt.date | None = None) -> bool:
    """신청 마감일이 이미 지났나 — 마감일 당일은 아직 접수 중으로 본다.

    2026-12-07: apply_end 가 비어 있고 마감 문구(deadline)에만 날짜가 있는 글이 마감 뒤에도
    'published' 로 남았다. 두 값 중 **읽히는 것**을 마감일로 본다(날짜 이중 확인 — 웹 isPastEnd 와 같은 규칙).
    기간 미상(빈 값)이나 날짜가 아닌 글자("상시모집" 등)는 마감으로 보지 않는다.
    """
    end_date = None
    parsed = normalize.ymd(apply_end)
    if parsed:
        end_date = dt.date.fromisoformat(parsed)
    else:
        # 마감 문구는 "2026-11-02 ~ 2026-11-22" 처럼 범위일 수 있다 — 마지막 날짜가 마감일이다
        dates = normalize.all_dates(deadline)
        if dates:
            end_date = dt.date.fromisoformat(dates[-1])
    if not end_date:
        return False
    return end_date < (today or today_kst())


def filter_closed(
    programs: Iterable[NormalizedProgram], *, today: dt.date | None = None
) -> tuple[list[NormalizedProgram], int]:
    """이미 신청이 끝난 글을 수집 직후에 뺀다 — 돌려주는 값: (남은 글, 뺀 건수).

    마감된 글은 어차피 목록·검색에 뜨지 않고 새로 공개할 수도 없다. 그런데도 수집 목록에 남겨 두면
    첨부 다운로드·최신순 자리(--limit)·2차 가공 대기열만 쓴다(2026-12-04).
    이미 DB 에 있던 글의 마감 처리는 `expire`(status='expired')가 따로 맡는다.
    """
    day = today or today_kst()
    alive: list[NormalizedProgram] = []
    closed = 0
    for program in programs:
        if is_expired_end(program.apply_end, program.deadline, today=day):
            closed += 1
            continue
        alive.append(program)
    return alive, closed

QUEUE_FIELDS = (
    "id", "source", "source_id", "name", "url", "category", "subcategory", "region",
    "provider", "agency", "contact", "target", "amount", "summary", "apply_method",
    "apply_start", "apply_end", "deadline", "status", "views", "posted_at", "author",
    "hashtags", "attachments", "updated_at", "extra", "content_hash", "attachment_text",
    "practice_text", "attachment_meta", "attachment_hash", "guide",
)


# ── 파일 입출력 ─────────────────────────────────────────────
def load_rows(path: str | Path) -> list[dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        items = data.get("items") or data.get("programs") or []
        return [item for item in items if isinstance(item, dict)]
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    raise ValueError(f"글 목록 형식이 아닙니다: {path}")


def write_rows(path: str | Path, rows: list[dict[str, Any]], *, queue: bool = False) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if queue:
        payload: Any = {
            "version": QUEUE_VERSION,
            "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "count": len(rows),
            "items": rows,
        }
    else:
        payload = rows
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def pick_balanced(
    programs: Iterable[NormalizedProgram],
    limit: int,
    *,
    per_source: int = 1,
    per_source_map: dict[str, int] | None = None,
) -> list[NormalizedProgram]:
    """최신순으로 limit 건을 고르되, 소스마다 최소 per_source 건은 남긴다.

    왜: 모든 게시판을 한 줄로 세워 20건을 자르면, 신규로 붙인 게시판(서울·경남 등)은 그 게시판의
    최신 글이 다른 게시판의 최근 글보다 오래됐다는 이유로 **통째로 0건**이 된다(지침 글은 몇 달에 1건).
    그러면 그 교육청 자료가 사이트에 영영 안 들어온다.

    순서: ① 소스별 최신 per_source 건을 먼저 예약 ② 남은 자리를 최신순으로 채움 ③ 최신순으로 정렬.
    per_source=0 이면 예전처럼 순수 최신순.
    """
    ordered = sorted(programs, key=lambda p: (p.posted_at or "", p.views), reverse=True)
    if not limit or limit <= 0 or per_source <= 0:
        return ordered[:limit] if limit else ordered
    guarantees = dict(per_source_map or {})
    reserved: list[NormalizedProgram] = []
    seen: dict[str, int] = {}
    for program in ordered:
        if seen.get(program.source, 0) < guarantees.get(program.source, per_source):
            reserved.append(program)
            seen[program.source] = seen.get(program.source, 0) + 1
    chosen = reserved[:limit]
    taken = {id(program) for program in chosen}
    for program in ordered:
        if len(chosen) >= limit:
            break
        if id(program) in taken:
            continue
        chosen.append(program)
        taken.add(id(program))
    return sorted(chosen, key=lambda p: (p.posted_at or "", p.views), reverse=True)


def row_to_program(row: dict[str, Any]) -> NormalizedProgram:
    """스냅샷·DB 행 → NormalizedProgram (첨부 내려받기·해시 계산을 다시 쓰기 위해)."""
    return NormalizedProgram(
        source=str(row.get("source") or ""),
        source_id=str(row.get("source_id") or ""),
        name=str(row.get("name") or ""),
        url=str(row.get("url") or ""),
        category=str(row.get("category") or ""),
        subcategory=str(row.get("subcategory") or ""),
        region=str(row.get("region") or "전국"),
        provider=str(row.get("provider") or ""),
        agency=str(row.get("agency") or ""),
        contact=str(row.get("contact") or ""),
        target=str(row.get("target") or ""),
        amount=str(row.get("amount") or ""),
        summary=str(row.get("summary") or ""),
        apply_method=str(row.get("apply_method") or ""),
        apply_start=row.get("apply_start") or None,
        apply_end=row.get("apply_end") or None,
        deadline=row.get("deadline") or None,
        status=str(row.get("status") or "open"),
        views=int(row.get("views") or 0),
        posted_at=row.get("posted_at") or None,
        author=str(row.get("author") or ""),
        hashtags=list(row.get("hashtags") or []),
        attachments=[dict(item) for item in row.get("attachments") or []],
        attachment_text=str(row.get("attachment_text") or ""),
        # 스냅샷에만 있는 값 — DB(001)에는 칸이 없어 DB 대기열로 돌 때는 첨부 본문으로 내려간다
        practice_text=str(row.get("practice_text") or ""),
        attachment_meta=[dict(item) for item in row.get("attachment_meta") or []],
        updated_at=row.get("updated_at") or None,
        # 2026-12-14: DB 에 body_text 칸이 생기면(005 초안) extra 없이도 본문을 쓴다.
        # 칸이 아직 없으면 row 에 그 키가 없을 뿐이라 그대로 동작한다.
        extra={
            **dict(row.get("extra") or {}),
            **({"body_text": str(row.get("body_text") or "")} if str(row.get("body_text") or "").strip() else {}),
        },
    )


def program_to_row(program: NormalizedProgram, *, guide: dict[str, Any] | None = None) -> dict[str, Any]:
    row = program.to_dict()
    # 신청방법 파편 — 조사로 시작하는 문장 꼬리("을 붙임과 같이…")는 저장하지 않는다.
    #   옛 스냅샷·DB 행에서 다시 올라와도 여기서 걸러진다(2027-01-01 pen_welfare:1162036).
    row["apply_method"] = normalize.sane_apply_method(row.get("apply_method"))
    # 제목의 공문투("…(안) 송부", "…에 관한 건")를 걷어낸다 — 목록 카드·검색 결과가 교직원 말로 보이게.
    # 원문 제목은 extra.title_raw 에 남겨 두고, content_hash 는 원문 제목으로 계산해 둔 값이라 그대로다.
    plain_name = plain.plain_title(program.name)
    if plain_name and plain_name != program.name:
        row["extra"] = {**dict(row.get("extra") or {}), "title_raw": program.name}
        row["name"] = plain_name
    # 웹(lib/program-status.ts)의 상태 값으로 맞춘다 — 신청 기간이 지난 글은 'expired'
    if is_expired_end(program.apply_end, program.deadline):
        row["status"] = "expired"
    else:
        row["status"] = "published"
    # 취소·철회된 공고도 마감과 같이 내린다 (2026-12-14). 지우지 않으므로 상세 주소는 그대로 열린다 —
    # 목록·검색·사이트맵에서만 빠지고, 화면에는 '마감' 안내가 뜬다. 새 글(pending)으로도 올리지 않는다
    # (취소 안내문이 '지금 신청 가능한 자료'로 공개되던 문제). 근거는 extra.cancel_hint 에 남긴다.
    cancel_hint = cancel.detect(program.name, program.summary, program.extra.get("body_text"), program.attachment_text)
    if cancel_hint and row["status"] != "expired":
        row["status"] = "expired"
        row["extra"] = {**(row.get("extra") or {}), "cancel_hint": cancel_hint}
    row["slug"] = slug_for(program.source, program.source_id)
    # 날짜 없이 적힌 상시·정기 접수 — 마감 칸이 비면 /open 이 '기간 확인'으로 밀어낸다(2026-12-11).
    # 원문(해설의 '언제' 칸, 처음부터 있던 요약)에 적힌 문구를 그대로 싣고, 날짜가 있는 글은 건드리지 않는다.
    if not row.get("apply_end") and not row.get("deadline"):
        phrase = normalize.always_period_phrase(((guide or {}).get("quick") or {}).get("when"))
        phrase = phrase or normalize.always_period_phrase(program.summary)
        if phrase:
            row["deadline"] = phrase
    # 본문 — 게시판 본문이 거의 없고 첨부(공고문·지침)에만 내용이 있는 글이 많다.
    # 그런 글은 첨부에서 읽은 내용을 **표시용으로 정리한** 본문으로 만든다.
    # 예전에는 첨부 글자를 그대로(파일명·목차·쪽번호·표 조각까지) 한 문단 8,000자로 올려
    # 화면이 읽을 수 없는 덩어리가 됐다(2026-12-05 점검: 공개 29건 중 7건).
    body_text = str(program.extra.get("body_text") or "")
    from_attachment = False
    # 화면 본문·공개 검사는 규칙 가공과 같은 분량(앞 8,000자)만 본다 — 전문을 저장해도 화면은 그대로다
    rule_body = rule_text(program.attachment_text)
    # 게시판 본문만 있는 공고(초등 시간강사·기간제 채용 등) — 첨부 없이 본문 네 줄이 전부다.
    # 200자 기준을 그대로 두면 이런 글은 본문을 화면에 올리지도, 공개하지도 못한다(2026-12-13 남문초).
    # 상투어를 걷어 낸 길이로 보고, 100자 이상이면 본문을 본문답게 그린다(quality 의 공고형 본문 예외와 짝).
    body_basis = len(normalize.strip_filler(body_text))
    # 본문 원문을 body_text 칸에도 싣는다 — DB 에 칸이 생기면(005 초안) 저장되고, 없으면 RPC 가 모르는
    # 키로 보고 버린다(오류 없음). 그래서 지금 넣어 두어도 안전하다. AI 대기열은 이 값을 원문으로 쓴다.
    if body_text.strip():
        row["body_text"] = body_text[:30000]
    if len(body_text.strip()) >= quality.MIN_BODY_CHARS:
        row["content_html"] = notice_body_html(body_text)
    else:
        structured = body_html(rule_body)
        row["content_html"] = structured or paragraphs_html(program.summary or "")
        from_attachment = bool(structured)
    # 요약 — 본문이 "붙임 참고" 한 줄뿐이면 첨부에서 뽑은 요약(guide.attachment_summary)을 쓴다
    # 먼저 게시판 본문이 번호 항목·날짜 토막이 붙은 덩어리일 수 있으니 첫 문장으로 다듬는다
    # (예: "…채용 계획을 다음과 같이 공고합니다. 1. 접수 기간: 2026. …" → "…공고합니다.")
    # 2026-12-12: 제목을 되풀이하고 "※ 기타 자세한 사항은 공고문을 참조바랍니다"만 붙은 요약은 버리고,
    # 그때는 첨부 요약·지원대상 등 실제 정보로 대신한다(tidy_summary → 빈 문자열).
    lead = normalize.tidy_summary(normalize.tidy_lead(row.get("summary") or ""), title=row.get("name") or "")
    row["summary"] = lead
    if guide is not None and len(lead) < 40:
        attachment_summary = normalize.tidy_summary(
            guide.get("attachment_summary") or "", title=row.get("name") or ""
        )
        if attachment_summary:
            row["summary"] = attachment_summary[:300]
    if not row["summary"] and guide is not None:
        # 2026-12-28: 요약이 빈 글은 guide(첨부 요약 · headline)에서 파생 — 있는 말만 쓰고 새 사실은 만들지 않는다
        # (goegn_help:1358668 이 AI 해설만 있고 summary 가 비어 /api/programs 요약이 빈칸이었다)
        row["summary"] = normalize.summary_from_guide(guide, title=row.get("name") or "")
    row["provider_name"] = program.provider
    row["managing_agency"] = program.agency
    row["benefit_type"] = program.extra.get("benefit_type", "")
    row["collected_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    row["source_updated_at"] = program.updated_at or program.posted_at
    row["registered_at"] = program.posted_at
    # 컬럼명은 apply_start·apply_end 다(001_edu_schema.sql). 예전에는 application_* 로 실어 보내
    # edu_apply_program RPC(payload->>'apply_end')가 빈 값을 받아, 모든 글의 신청기간이 null 이 됐다.
    row["apply_start"] = program.apply_start
    row["apply_end"] = program.apply_end
    # 본문이 "※ 세부내용 첨부파일 확인" 뿐이라 기간을 못 읽은 글 — 첨부한 공고문의 '접수·신청' 라벨 구간에서 읽는다.
    # 게시판 본문·접수기간 필드와 **다른** 기간이면 첨부 공고문(원문)을 우선하고 충돌을 extra.date_conflict 에 남긴다
    # (2026-12-24 pen_job:1187309 — 게시판 12.23.~1.6. vs 공고문·접수필드 12.24.~1.5.).
    # 이미 지난 기간은 쓰지 않는다(공개 글을 'expired' 로 잘못 내리지 않게). 2026-12-10 유아놀이상담사 글.
    if len(program.attachment_text.strip()) >= 80:
        start, end = normalize.parse_application_period(
            program.attachment_text, posted_at=program.posted_at
        )
        board_start = row.get("apply_start")
        board_end = row.get("apply_end") or normalize.ymd(row.get("deadline"))
        if end and end >= str(today_kst()):
            if not board_end and not row.get("deadline"):
                # 기간을 아예 못 읽은 글 — 첨부에서 채운다
                row["apply_start"] = start
                row["apply_end"] = end
                row["deadline"] = (
                    normalize.parse_deadline(program.attachment_text, posted_at=program.posted_at) or end
                )
                filled = True
            elif (
                ((start or board_start) != board_start or end != board_end)
                and _near_dates(start, board_start)
                and _near_dates(end, board_end)
            ):
                # 기간이 이미 있는데 첨부 공고문과 가깝게 어긋난다 — 공고문을 우선하고 충돌을 기록한다
                extra = dict(row.get("extra") or {})
                conflict = dict(extra.get("date_conflict") or {})
                conflict["board"] = {"start": board_start, "end": board_end}
                conflict["attachment"] = {"start": start, "end": end}
                conflict["chosen"] = "attachment"
                extra["date_conflict"] = conflict
                row["extra"] = extra
                row["apply_start"] = start or board_start
                row["apply_end"] = end
                row["deadline"] = (
                    normalize.parse_deadline(program.attachment_text, posted_at=program.posted_at) or end
                )
                filled = True
            else:
                filled = False
            # 요일로 확인하지 못해 1년 이상 미래로 남은 날짜 — 연도 오기 후보를 기록한다(2026-12-19)
            if filled and any(
                normalize.future_date_suspect(value, posted_at=program.posted_at)
                for value in (row["apply_start"], row["apply_end"], row["deadline"])
            ):
                row["extra"] = {**(row.get("extra") or {}), "date_suspect": True}
        else:
            filled = False
        # 첨부 공고문 접수기간이 게시판 접수기간과 다르면 **값은 그대로 두고** 사실만 남긴다 (2026-12-30).
        # pen_job:1188031 — 게시판 2026. 12. 29.~12. 31. 17:00, 첨부 "가. 접수 기간: 2026. 12. 21.(월)".
        # 게시판 기간을 첨부로 고친 글(filled)은 이미 extra.date_conflict 에 양쪽 값이 있어 겹치지 않게 건너뛴다.
        conflict = (
            None
            if filled
            else refine.schedule_conflict(
                board_start, board_end, program.attachment_text, posted_at=program.posted_at
            )
        )
        if conflict:
            row["extra"] = {**(row.get("extra") or {}), "schedule_conflict": conflict}
            # 게시판 날짜가 1년 오타(2026-01-04 ← 2027-01-04)라 첨부 공고문을 채택한 필드는 값을 고친다.
            #   pen_job:1188313 — 게시판 목록 필드 2026-01-04(월), 첨부·본문 2027-01-04(월).
            #   나머지 충돌은 예전처럼 플래그만 남기고 게시판 값을 그대로 둔다(chosen='board').
            if conflict.get("chosen") == "attachment":
                attachment = conflict.get("attachment") or {}
                for field in conflict.get("year_typo") or ():
                    key = f"apply_{field}"
                    if attachment.get(field):
                        old_end = row.get(key) if field == "end" else None
                        row[key] = attachment[field]
                        if old_end and normalize.ymd(row.get("deadline")) == normalize.ymd(old_end):
                            row["deadline"] = attachment[field]
    row["district"] = None
    if guide is not None:
        row.update(refine.columns_from_guide(guide))
        # 첨부 공고문에 "마감일(2027. 1. 4.) 16:00까지" 처럼 라벨이 붙은 명시 마감이 있으면 본문에서 읽은 날짜보다
        # 그것을 우선한다 (2026-12-29 gne_job:20261228090916163 — 본문 첫 '…까지'인 면접 입실 시각 2027-01-09 를
        # 마감으로 쓰고 있었다). 신청 종료일(apply_end)이 있는 글은 그 구간을 그대로 둔다.
        guide_deadline = normalize.ymd((guide.get("deadline") or {}).get("date"))
        if guide_deadline and not row.get("apply_end"):
            row["deadline"] = guide_deadline
        # 본문까지 한 번 더 본다 — 첨부에서 만든 본문이 덤프 모양이면 공개하지 않는다(2026-12-05)
        row["guide"] = quality.annotate(
            guide,
            attachment_chars=len(rule_body),
            body_chars=body_basis,
            content_html=row["content_html"] if from_attachment else None,
        )
    # 마감일은 신청 시작일보다 앞설 수 없다 — 사례 문장 날짜 등을 잘못 집었으면 신청 끝일로 보정(2026-12-26)
    row["deadline"] = _sane_deadline(row.get("deadline"), row.get("apply_start"), row.get("apply_end"))
    return row


def _sane_deadline(deadline: str | None, apply_start: str | None, apply_end: str | None) -> str | None:
    """마감일이 신청 시작일보다 앞서면 신청 끝일로 바꾼다 — 마감일은 접수보다 먼저 올 수 없다.

    2026-12-26 gne_biz:20260921090459902: 첨부의 경력 산정 사례 문장
    "A학교 2013.3.1.~ 2014.2.28.까지 (기간제, 대체 등) 1년 근무 후 퇴사"를 마감일로 읽어
    /api/programs 마감일이 2014-02-28 이 됐다(화면·JSON-LD 는 apply_end 2027-02-28).
    사례 문맥 제외(normalize.parse_deadline)와 함께 이 불변식으로 한 번 더 막는다.
    """
    day = normalize.ymd(deadline)
    start = normalize.ymd(apply_start)
    end = normalize.ymd(apply_end)
    if day and start and end and day < start:
        return end
    return deadline


def slug_for(source: str, source_id: str) -> str:
    """URL 에 쓰는 슬러그 — `cbe-welfare-1569968` 처럼 출처와 글 번호가 남게."""
    base = re.sub(r"[^a-z0-9]+", "-", (source or "edu").lower()).strip("-") or "edu"
    number = re.sub(r"[^0-9a-zA-Z]+", "", str(source_id))[:24] or "post"
    return f"{base}-{number}"


# 첨부 공고문과 게시판 기간이 이만큼(일) 안에서 어긋나면 같은 공고의 다른 표기로 본다 —
# 그보다 멀리 떨어진 기간은 첨부의 다른 일정(수업·계약 기간)을 잘못 집은 것이다(2026-12-24 1187301).
DATE_CONFLICT_DAYS = 14


def _near_dates(left: str | None, right: str | None, days: int = DATE_CONFLICT_DAYS) -> bool:
    """두 날짜가 `days` 일 이내인가 — 한쪽이 비면 판단을 미룬다(True)."""
    if not left or not right:
        return True
    try:
        return abs((dt.date.fromisoformat(str(left)[:10]) - dt.date.fromisoformat(str(right)[:10])).days) <= days
    except ValueError:
        return False


def paragraphs_html(text: str) -> str:
    """외부 HTML 을 그대로 싣지 않는다 — 글자만 받아 문단으로 다시 만든다."""
    import html as html_lib

    parts = [p.strip() for p in re.split(r"\n{2,}", normalize.clean(text.replace("\r", ""))) if p.strip()]
    return "\n".join(f"<p>{html_lib.escape(p)}</p>" for p in parts[:80])


def notice_body_html(text: str) -> str:
    """본문형 공고의 화면 본문 — 줄 하나를 문단 하나로 그린다.

    첨부 없이 게시판 본문만 있는 글은 줄이 곧 항목이다("1. 소지자격 …", "2. 채용분야 …").
    줄바꿈을 살리지 않으면 다섯 줄이 한 문단으로 붙어 읽기 어렵다(2026-12-13 남문초 시간강사).
    """
    import html as html_lib

    lines = [line.strip() for line in str(text or "").replace("\r", "").split("\n") if line.strip()]
    if len(lines) > 1 and max(len(line) for line in lines) <= 300:
        return "\n".join(f"<p>{html_lib.escape(line)}</p>" for line in lines[:80])
    return paragraphs_html(text)


def body_html(text: str, *, limit: int = 1500) -> str:
    """첨부 본문 → 화면용 본문(제목·불릿·문단).

    `plain.display_blocks` 가 파일명·목차·쪽번호·표 조각을 걷어낸 블록을 주면 허용 태그(h3·p·ul·li)로
    다시 그린다. 글자를 새로 만들지 않고, 1,500자에서 문장 경계로 끊는다. 정리하고 나서 남는 내용이
    없으면 빈 문자열 — 호출부가 요약으로 내려간다.
    """
    import html as html_lib

    blocks = plain.display_blocks(text, limit=limit)
    if not blocks:
        return ""
    parts: list[str] = []
    bullets: list[str] = []

    def flush_bullets() -> None:
        if bullets:
            items = "".join(f"<li>{html_lib.escape(item)}</li>" for item in bullets)
            parts.append(f"<ul>{items}</ul>")
            bullets.clear()

    for kind, body in blocks:
        if not body.strip():
            continue
        if kind == "bullet":
            bullets.append(body)
            continue
        flush_bullets()
        if kind == "heading":
            parts.append(f"<h3>{html_lib.escape(body)}</h3>")
        else:
            parts.append(f"<p>{html_lib.escape(body)}</p>")
    flush_bullets()
    return "\n".join(parts)


# ── 대기열 ──────────────────────────────────────────────────
def needs_refine(row: dict[str, Any]) -> bool:
    """해설이 없거나, 첨부 본문이 바뀌었거나, 가공 규칙이 바뀌었으면 다시 가공한다."""
    guide = row.get("guide") or {}
    if not guide or (not guide.get("headline") and not guide.get("attachment_summary") and not guide.get("quick")):
        return True
    # 규칙(버전)이 바뀌면 옛 해설을 그대로 두지 않는다 — 목차 요약·사례 함정이 남지 않게(2026-12-05)
    if str(guide.get("version") or "") != str(refine.GUIDE_VERSION):
        return True
    return str(guide.get("attachment_hash") or "") != str(row.get("attachment_hash") or "")


def export_pending(
    rows: Iterable[dict[str, Any]],
    *,
    limit: int = 30,
    skip_closed: bool = True,
    only_missing: bool = True,
) -> list[dict[str, Any]]:
    picked: list[dict[str, Any]] = []
    for row in rows:
        if not row.get("id"):
            continue
        if skip_closed and str(row.get("status")) == "closed":
            continue
        if only_missing and not needs_refine(row):
            continue
        picked.append({key: row.get(key) for key in QUEUE_FIELDS if key in row})
    picked.sort(key=lambda item: (-int(item.get("views") or 0), str(item.get("apply_end") or "9999-12-31")))
    return picked[:limit] if limit else picked


def refine_items(
    items: Iterable[dict[str, Any]],
    *,
    generated_at: dt.datetime | None = None,
    rules: "refine.RefineRules | None" = None,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in items:
        guide = refine.build_guide(item, generated_at=generated_at, rules=rules)
        guide["attachment_hash"] = str(item.get("attachment_hash") or "")
        row = {key: item.get(key) for key in QUEUE_FIELDS if key in item}
        row.update(refine.columns_from_guide(guide))
        row["guide"] = guide
        out.append(row)
    return out


MERGED_KEYS = ("attachment_summary", "amount", "target", "documents", "pitfalls", "guide")


def merge_rows(snapshot: Iterable[dict[str, Any]], refined: Iterable[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """가공 결과를 스냅샷에 합친다 — 스냅샷 순서를 지키고, 없는 id 는 무시한다."""
    by_id = {str(row.get("id")): row for row in refined if row.get("id")}
    merged: list[dict[str, Any]] = []
    changed = 0
    for row in snapshot:
        update = by_id.get(str(row.get("id")))
        if not update:
            merged.append(row)
            continue
        new_row = dict(row)
        for key in MERGED_KEYS:
            if key in update:
                new_row[key] = update[key]
        if new_row != row:
            changed += 1
        merged.append(new_row)
    return merged, changed


# ── 반영 ────────────────────────────────────────────────────
def upsert_payload(row: dict[str, Any]) -> dict[str, Any]:
    """edu_upsert_program(payload) — DB 함수가 읽는 키만 담는다."""
    return normalize.deep_strip({
        "id": row.get("id") or "",
        "slug": row.get("slug") or slug_for(str(row.get("source") or ""), str(row.get("source_id") or "")),
        "source": row.get("source") or "",
        "source_id": row.get("source_id") or "",
        "name": row.get("name") or "",
        "url": row.get("url") or "",
        "category": row.get("category") or "",
        "region": row.get("region") or "전국",
        "provider_name": row.get("provider_name") or row.get("provider") or "",
        "managing_agency": row.get("managing_agency") or row.get("agency") or "",
        "contact": row.get("contact") or "",
        "target": row.get("target") or "",
        "amount": row.get("amount") or "",
        "summary": row.get("summary") or "",
        "apply_method": normalize.sane_apply_method(row.get("apply_method") or ""),
        "apply_start": row.get("apply_start") or "",
        "apply_end": row.get("apply_end") or "",
        "deadline": row.get("deadline") or "",
        "status": row.get("status") or "open",
        "views": int(row.get("views") or 0),
        "posted_at": row.get("posted_at") or "",
        "author": row.get("author") or "",
        "hashtags": list(row.get("hashtags") or []),
        # 빈 배열을 보내면 DB 의 기존 첨부를 [] 로 덮어쓴다(2026-12-02 확인).
        # 첨부를 못 읽은 글을 다시 올릴 때 첨부 목록이 사라지지 않게, 없으면 키를 싣지 않는다.
        **({"attachments": list(row.get("attachments"))} if row.get("attachments") else {}),
        "attachment_text": row.get("attachment_text") or "",
        **({"attachment_meta": list(row.get("attachment_meta"))} if row.get("attachment_meta") else {}),
        "attachment_hash": row.get("attachment_hash") or "",
        "content_hash": row.get("content_hash") or "",
        "content_html": row.get("content_html") or "",
        "extra": dict(row.get("extra") or {}),
        "updated_at": row.get("updated_at") or "",
        "collected_at": row.get("collected_at") or "",
        "source_updated_at": row.get("source_updated_at") or "",
        "registered_at": row.get("registered_at") or "",
    })


def refined_payload(row: dict[str, Any]) -> dict[str, Any]:
    """edu_apply_refined(payload) — 해설 컬럼 + refined_at 갱신."""
    guide = dict(row.get("guide") or {})
    guide.setdefault("attachment_hash", row.get("attachment_hash") or "")
    return normalize.deep_strip({
        "id": row.get("id") or "",
        "content_hash": row.get("content_hash") or "",
        "attachment_hash": row.get("attachment_hash") or "",
        "attachment_summary": row.get("attachment_summary") or "",
        "amount": row.get("amount") or "",
        "target": row.get("target") or "",
        "documents": list(row.get("documents") or []),
        "pitfalls": list(row.get("pitfalls") or []),
        "guide": guide,
    })


def correction_payload(row: dict[str, Any], *, previous_guide: dict[str, Any] | None = None, include_guide: bool = True) -> dict[str, Any]:
    """이미 공개된 글의 해설·함정 칸만 바로잡는 payload — 요약·서류 칸은 그대로 둔다.

    함정(`pitfalls`)은 늘 싣는다 — 추출 규칙을 고쳤을 때 옛 조문·정의 문장이 공개 글에 남지 않게.
    화면은 `programs.pitfalls` 가 비면 `guide.mistakes` 로 내려가므로(`lib/detail-blocks.ts`),
    `guide` 도 같이 보내 `mistakes` 를 새 결과로 맞춘다. 새로 뽑은 절차가 없으면
    `previous_guide`(DB의 지금 해설)의 절차를 남기는 `merge_guide` 를 거친다.
    """
    guide = dict(row.get("guide") or {})
    guide.setdefault("attachment_hash", row.get("attachment_hash") or "")
    guide["mistakes"] = list(row.get("pitfalls") or [])
    if previous_guide:
        guide = merge_guide(previous_guide, guide)
    payload = {
        "id": row.get("id") or "",
        "content_hash": row.get("content_hash") or "",
        "attachment_hash": row.get("attachment_hash") or "",
        "pitfalls": list(row.get("pitfalls") or []),
    }
    if include_guide:
        payload["guide"] = guide
    return payload


def merge_guide(previous: dict[str, Any] | None, fresh: dict[str, Any] | None) -> dict[str, Any]:
    """옛 해설(DB)과 새 해설을 합친다 — 새로 뽑은 값이 이기되, 새로 못 뽑은 절차는 옛 것을 남긴다.

    함정(`mistakes`)은 새 결과를 그대로 쓴다. 빈 목록이면 옛 조문이 남지 않도록 비운다.
    2026-12-02: 첨부 본문을 2,500자만 저장하므로 다시 뽑으면 실무 절차가 비는 글이 있다.
    그때 옛 절차를 지키지 않으면 정정이 아니라 퇴행이다(PR #8 과 같은 이유).
    """
    old = dict(previous or {})
    new = dict(fresh or {})
    merged = {**old, **new}
    merged["mistakes"] = list(new.get("mistakes") or [])
    if not has_practice(new) and has_practice(old):
        # 다만 "일정표라서 절차가 아니다" 처럼 규칙이 확인한 경우는 되살리지 않는다
        if not (new.get("practice") or {}).get("reason"):
            merged["practice"] = old["practice"]
    return merged


def has_practice(guide: dict[str, Any] | None) -> bool:
    """화면에 그릴 실무 절차가 있는가 — confidence none/빈 단계만 있는 해설은 절차가 아니다."""
    practice = (guide or {}).get("practice")
    if not isinstance(practice, dict):
        return False
    return bool(practice.get("steps") or practice.get("approvalNote"))


# ── AI 가 쓴 뒤에만 공개 ────────────────────────────────
# 새 글은 'pending' 으로 들어간다 — 화면(VISIBLE_STATUS)·공개 RLS 에 없는 값이라 어디에도 안 나온다.
# AI 2차 가공(ai_refine.apply)이 검사를 통과한 해설을 쓰면 그때 'published' 가 된다.
PENDING_STATUS = "pending"
SKIPPED_STATUS = "skipped"  # AI 가 "이 글은 올리지 않는다"고 판단한 글 — 원문이 바뀌면 다시 pending
AI = "ai"


def is_ai(state: dict[str, Any] | None) -> bool:
    return bool(state) and (state or {}).get("refined_by") == AI


def upsert_status(row: dict[str, Any], state: dict[str, Any] | None) -> str | None:
    """규칙 경로가 edu_upsert_program 에 실어 보낼 status — None 이면 싣지 않는다(DB 값 유지).

    규칙 경로는 글을 공개로 올리지 못한다: 새 글은 pending, AI 를 기다리는 글은 그대로 둔다.
    이미 공개돼 있던 글(AI 도입 전 글 포함)의 상태 처리는 예전과 같다.
    """
    status = str(row.get("status") or "")
    if state is None:
        return status if status == "expired" else PENDING_STATUS
    current = str(state.get("status") or "")
    if current == PENDING_STATUS:
        return "expired" if status == "expired" else None
    if current == SKIPPED_STATUS:
        changed = str(row.get("content_hash") or "") != str(state.get("content_hash") or "")
        return PENDING_STATUS if changed else None
    # 마감·은퇴로 내려간 글이 다시 열릴 때(마감 연장 등) AI 해설이 없으면 공개가 아니라 대기로 —
    # 예전에는 pending 이던 글이 expired 를 거쳐 AI 없이 published 로 올라갈 수 있었다(2026-12-13 점검).
    if status == "published" and current not in ("published", "draft") and not is_ai(state):
        return PENDING_STATUS
    return status or None


# ── 은퇴한 수집 소스 정리 ──────────────────────────────
# 소스 목록(sources.SOURCES)에서 뺀 소스의 기존 글은 'retired' 로 내린다. 지우지 않는다.
RETIRED_STATUS = "retired"
# 안전 가드 ① — 활성 소스가 이보다 적으면 레지스트리가 고장 난 것으로 보고 한 건도 손대지 않는다
RETIRE_MIN_ACTIVE = 5
# 안전 가드 ② — 공개 글의 절반을 넘고 5건 넘게 한꺼번에 내려가면 사람이 한 번 보게 한다(--force)
RETIRE_GUARD_ROWS = 5
RETIRE_GUARD_SHARE = 0.5
# 은퇴한 소스라도 내리지 않고 남기는 글 — 2026-12-27 사용자 결정("기존 건만 유지하고 나머지는 은퇴").
# 전북 재무과(jbe_budget)는 21일 연속 접속 끊김으로 소스를 은퇴했지만, 그 전에 들어온 공개 글 1건
# (jbe_budget:1140057 "2026년도 공무원 주택임차비 지원 계획")은 그대로 보존한다. jbe_budget 글은 이 1건뿐이다.
RETIRE_PRESERVE_IDS = frozenset({"jbe_budget:1140057"})


def orphan_rows(
    rows: Iterable[dict[str, Any]],
    active: Iterable[str],
    *,
    preserve: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    """보이는 글 중 지금 수집 목록(active)에 없는 소스의 글만 고른다.

    기준은 **소스 레지스트리**이지 '오늘 수집 0건'이 아니다 — 게시판이 잠깐 죽어 0건인 것과
    소스 목록에서 은퇴한 것은 다르다. 그래서 오늘 스냅샷을 보지 않고 레지스트리로만 판단한다.
    preserve(기본 RETIRE_PRESERVE_IDS)에 있는 글 id 는 은퇴한 소스라도 그대로 둔다.
    """
    codes = {str(code) for code in (active or []) if code}
    keep = RETIRE_PRESERVE_IDS if preserve is None else {str(value) for value in preserve if value}
    return [
        row
        for row in rows
        if str(row.get("source") or "") not in codes and str(row.get("id") or "") not in keep
    ]


def retire_orphan_sources(
    db: Supabase,
    *,
    active: Iterable[str] | None = None,
    dry_run: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    """수집 목록에서 빠진(은퇴한) 소스의 공개 글을 비공개(status='retired')로 내린다.

    RETIRE_PRESERVE_IDS 에 있는 글은 은퇴한 소스라도 내리지 않고 그대로 둔다(보존).
    돌려주는 값: {"retired": 내린(드라이런이면 내릴) 건수, "sources": {코드: 건수}, "skipped": 이유,
               "preserved": 보존 목록에 걸려 남긴 글 id 목록}
    """
    if active is None:
        # 순환 임포트를 피하려고 함수 안에서 읽는다
        from .sources import SOURCES

        active = SOURCES
    codes = [str(code) for code in active if code]
    result: dict[str, Any] = {"retired": 0, "sources": {}, "skipped": None, "preserved": []}
    if len(codes) < RETIRE_MIN_ACTIVE and not force:
        result["skipped"] = (
            f"활성 소스가 {len(codes)}개뿐입니다(최소 {RETIRE_MIN_ACTIVE}개) — "
            "레지스트리가 고장 난 것으로 보고 건너뜁니다(--force 로 실행)"
        )
        return result
    rows = db.visible_program_sources()
    orphans = orphan_rows(rows, codes)
    # 보존 목록에 막혀 내리지 않은 글 — 남긴 건수를 로그·테스트에서 볼 수 있게 따로 남긴다
    result["preserved"] = [
        str(row.get("id") or "")
        for row in orphan_rows(rows, codes, preserve=())
        if str(row.get("id") or "") in RETIRE_PRESERVE_IDS
    ]
    if not orphans:
        return result
    by_source: dict[str, int] = {}
    for row in orphans:
        code = str(row.get("source") or "")
        by_source[code] = by_source.get(code, 0) + 1
    result["sources"] = by_source
    result["retired"] = len(orphans)
    share = len(orphans) / max(1, len(rows))
    if not force and len(orphans) > RETIRE_GUARD_ROWS and share > RETIRE_GUARD_SHARE:
        result["retired"] = 0
        result["skipped"] = (
            f"보이는 글 {len(rows)}건 중 {len(orphans)}건({share:.0%})이 은퇴 소스입니다 — "
            "한 번에 너무 많이 내려가므로 건너뜁니다(--force 로 실행)"
        )
        return result
    if dry_run:
        result["skipped"] = "dry-run"
        return result
    result["retired"] = db.retire_programs([str(row["id"]) for row in orphans])
    return result


def expire_programs(db: Supabase, *, today: dt.date | None = None, dry_run: bool = False) -> int:
    """신청 기간이 지난 글을 status='expired' 로 내린다 — 지우지 않으므로 같은 주소로 계속 열린다.

    수집은 하루 몇십 건만 보므로, 오래된 글은 수집에서 빠지는 순간 상태를 갱올 기회가 없다.
    화면은 날짜로도 한 번 더 거르지만(lib/deadline.ts), 상세 페이지의 '마감' 안내·noindex 는
    status 에 달려 있어 DB 에서도 맞춰 준다(2026-12-04). 초안(draft)은 건드리지 않는다.
    돌려주는 값: 내린(내릴) 건수.
    """
    return db.expire_programs(str(today or today_kst()), dry_run=dry_run)


# ── 취소·철회된 공고 내리기 (2026-12-14) ──────────────────────
# 제목·본문에 취소·철회·무기한 연기가 있고, 그 말이 '안내 문구'가 아니라 **이 공고의 취소**를 말하면
# 마감과 같은 처리(status='expired')를 한다. 판정은 cancel.detect 한 곳(cancel.py)이 맡는다.
#
# 가드 ② — 한 번에 공개 글의 1/5 을 넘고 5건을 넘게 내리면 사람이 한 번 보게 건너뛴다.
# (정규식을 잘못 건드리면 공개 글이 통째로 내려가 보이는 일이 생긴다 — retire 와 같은 이유)
CANCEL_GUARD_ROWS = 5
CANCEL_GUARD_SHARE = 0.2


def expire_cancelled_programs(db: Supabase, *, dry_run: bool = False) -> dict[str, Any]:
    """공개 중인 글 중 취소·철회된 것을 status='expired' 로 내린다 — 지우지 않는다(주소 유지).

    수집은 하루 몇십 건만 보므로, 이미 공개된 글의 본문이 취소로 바뀌어도 그 글을 다시 읽을 기회가
    없을 수 있다. 그래서 제목·요약만 가법게 훑어(첨부 전문은 읽지 않는다) 걸린 글을 내린다.
    본문(첨부)에만 취소가 적힌 경우는 그 글을 다시 수집·가공할 때 program_to_row 가 맡는다.

    돌려주는 값: {"cancelled": 내린(드라이런이면 내릴) 건수, "hits": [(id, 근거)], "skipped": 이유}
    """
    rows = db.published_program_titles()
    hits: list[tuple[str, str]] = []
    for row in rows:
        program_id = str(row.get("id") or "")
        if not program_id:
            continue
        hint = cancel.detect(str(row.get("name") or ""), str(row.get("summary") or ""))
        if hint:
            hits.append((program_id, hint))
    result: dict[str, Any] = {"cancelled": 0, "hits": hits, "skipped": None}
    if not hits:
        return result
    share = len(hits) / max(1, len(rows))
    if len(hits) > CANCEL_GUARD_ROWS and share > CANCEL_GUARD_SHARE:
        result["skipped"] = (
            f"공개 글 {len(rows)}건 중 {len(hits)}건({share:.0%})이 취소로 걸렸습니다 — "
            "한 번에 너무 많이 내려가므로 건너뜁니다(규칙을 확인하세요)"
        )
        return result
    if dry_run:
        result["cancelled"] = len(hits)
        result["skipped"] = "dry-run"
        return result
    result["cancelled"] = db.mark_cancelled([program_id for program_id, _ in hits])
    return result


# ── 공개 글 분야 재판정 (2026-12-27) ───────────────────────
# 한 번에 공개 글의 1/5 을 넘고 5건을 넘게 바뀌면 규칙을 잘못 건드렸을 수 있어 건너뛴다(취소·은퇴 정리와 같은 가드).
RECLASSIFY_GUARD_ROWS = 5
RECLASSIFY_GUARD_SHARE = 0.2


def reclassify_published(db: Supabase, *, dry_run: bool = False) -> dict[str, Any]:
    """공개 글 제목으로 분야(classify)를 다시 판정해, 지금 분야와 다르면 category 칸만 고친다.

    2026-12-27 pen_job:1185851(금성고 2027 기간제교사 채용): 12-09 분류 개선 전에 들어온 글이
    게시판 최신 10건 밖으로 밀려 다시 수집되지 않아, 제목이 '기간제교사'인데 분야가 '제휴·생활'로
    남아 있었다(라이브 /api/programs · JSON-LD serviceType · 브레드크럼). 지금 classify(제목)은
    '기간제·공무직'을 돌려준다.

    재판정은 **제목**만 본다 — 요약을 본문으로 넘기면 원문 전체(본문)로 분류했던 글에서 본문 1점짜리
    낱말(강사·수당)로 분야가 뒤집힐 수 있다(2026-12-27 라이브 67행 재현: 제목만 3행 · 제목+요약 6행).
    규칙이 바뀌어 낡은 행들은 제목에 근거가 있다(1185851 기간제교사, ice_labor:3363913 교섭·합의서,
    goegn_help:1358668 복무). 제목에 근거가 없으면 지금 분야를 그대로 둔다(classify 의 default).

    지금 분야와 다른 글만 patch_program(원문 지문 조건부)으로 category 만 바꾼다(content_hash·guide·
    deleted_at·기간은 건드리지 않는다). 돌려주는 값: {"checked", "changed": [(id, 옛 분야, 새 분야)],
    "fixed", "skipped"}
    """
    rows = db.published_program_meta()
    changed: list[tuple[str, str, str]] = []
    for row in rows:
        program_id = str(row.get("id") or "")
        old = str(row.get("category") or "").strip()
        name = str(row.get("name") or "")
        if not program_id or not old or not name:
            continue
        new = normalize.classify(name, default=old)
        if new and new != old:
            changed.append((program_id, old, new))
    result: dict[str, Any] = {"checked": len(rows), "changed": changed, "fixed": 0, "skipped": None}
    if not changed:
        return result
    share = len(changed) / max(1, len(rows))
    if len(changed) > RECLASSIFY_GUARD_ROWS and share > RECLASSIFY_GUARD_SHARE:
        result["skipped"] = (
            f"공개 글 {len(rows)}건 중 {len(changed)}건({share:.0%})의 분야가 달라집니다 — "
            "한 번에 너무 많이 바뀌므로 건너뜁니다(분류 규칙을 확인하세요)"
        )
        return result
    if dry_run:
        result["skipped"] = "dry-run"
        return result
    hashes = {str(row.get("id")): str(row.get("content_hash") or "") for row in rows if row.get("id")}
    for program_id, _old, new in changed:
        saved = db.patch_program(program_id, {"category": new}, content_hash=hashes.get(program_id, ""))
        if saved:
            result["fixed"] += 1
    return result


# ── 본문 없는 글 다시 읽기(detail-refill) ─────────────────
# 매일 수집은 게시판 1쪽만 본다. 그 회차에 상세 조회가 실패하면 본문 0자로 저장되고, 글이 1쪽에서
# 밀려나면 영영 다시 읽히지 않는다 — 2026-12-15 pen_job:1186295 가 그랬다(원문엔 본문이 살아 있는데
# 라이브 404, status='pending' 영구 대기). 저장된 글 주소로 상세만 다시 읽어 채운다.
DETAIL_REFILL_TRIES = 3  # 세 번 실패하면 다음 수집·리필을 기다린다(매일 같은 글에 요청을 쓰지 않게)


def detail_refill(
    db: Supabase,
    *,
    limit: int = 3,
    fetch: Callable[[str, str, str], dict[str, Any] | None] | None = None,
    dry_run: bool = False,
    progress: Callable[[str, int], None] | None = None,
) -> dict[str, Any]:
    """본문이 빈 대기·공개 글을 저장된 주소로 다시 읽어 본문·대상·기간을 채운다 (2026-12-15).

    fetch(source, source_id, name) 는 게시판 상세를 다시 읽어 DB 칸(dict)을 돌려주는 함수다
    (cli 가 어댑터로 만든다 — pipeline 은 수집 소스를 모른 채로 둔다). None 이면 못 읽은 것이다.
    한 번에 limit 건까지만 시도하고, 실패는 extra.detail_refill_tries 에 남겨 DETAIL_REFILL_TRIES 번에서 그만둔다.
    """
    report: dict[str, Any] = {"filled": [], "failed": [], "skipped": [], "errors": [], "dry_run": dry_run}
    if fetch is None:
        return report
    try:
        rows = db.rows_without_source_text(limit=limit * 4)
    except Exception as error:  # noqa: BLE001 - 칸이 없는 DB(005 이전)·일시 오류면 이번 회차는 건너뛴다
        report["errors"].append({"id": "", "error": f"{type(error).__name__}: {error}"})
        return report
    attempts = 0
    for row in rows:
        if attempts >= limit:
            break
        program_id = str(row.get("id") or "")
        extra = row.get("extra") if isinstance(row.get("extra"), dict) else {}
        tries = int(extra.get("detail_refill_tries") or 0)
        if tries >= DETAIL_REFILL_TRIES:
            report["skipped"].append(program_id)
            continue
        attempts += 1
        fields: dict[str, Any] | None = None
        try:
            fields = fetch(str(row.get("source") or ""), str(row.get("source_id") or ""), str(row.get("name") or ""))
        except Exception as error:  # noqa: BLE001 - 한 글의 상세가 막혀도 나머지는 본다
            report["errors"].append({"id": program_id, "error": f"{type(error).__name__}: {error}"})
        sentinel = {**extra, "detail_refill_tries": tries + 1}
        if not fields:
            if not dry_run:
                try:
                    db.patch_program(program_id, {"extra": sentinel}, content_hash=str(row.get("content_hash") or ""))
                except Exception as error:  # noqa: BLE001 - 한 건이 실패해도 나머지는 본다
                    report["errors"].append({"id": program_id, "error": f"{type(error).__name__}: {error}"})
            report["failed"].append(program_id)
            continue
        patch = {key: value for key, value in fields.items() if key != "extra" and value not in (None, "")}
        patch["extra"] = {**sentinel, **(fields.get("extra") or {})}
        if not dry_run:
            try:
                saved = db.patch_program(program_id, patch, content_hash=str(row.get("content_hash") or ""))
            except Exception as error:  # noqa: BLE001 - 칸이 없는 DB(005 이전) 등
                report["errors"].append({"id": program_id, "error": f"{type(error).__name__}: {error}"})
                continue
            if not saved:
                report["skipped"].append(program_id)  # 그사이 원문이 바뀐 글 — 다음 수집이 맡는다
                continue
        report["filled"].append(program_id)
        if progress:
            progress(program_id, len(str(patch.get("body_text") or "")))
    report["remaining"] = max(0, len(rows) - len(report["filled"]) - len(report["failed"]) - len(report["skipped"]))
    return report


# ── 원문 전문 다시 채우기(source-refill) ───────────────────
def refill_targets(states: Iterable[dict[str, Any]], *, today: dt.date | None = None) -> list[dict[str, Any]]:
    """전문이 아직 안 채워진 글(source.is_full 아님) — 대기(pending) 먼저, 그다음 조회수 많은 순.

    공개·대기 상태이고 마감 전인 글만 본다. 마감된 글의 첨부는 다시 받지 않는다.
    한 번 이상 실패한 글(meta 에 tries)은 아직 시도 안 한 글 뒤로 보낸다 — 실패 글이 매일 예산을 먼저 쓰지 않게.
    """
    found = [
        state
        for state in states
        if str(state.get("status") or "") in (PENDING_STATUS, "published", "draft")
        and not is_expired_end(state.get("apply_end"), today=today)
        and not source.is_full(state)
    ]
    found.sort(
        key=lambda state: (
            any(isinstance(meta, dict) and meta.get("tries") for meta in state.get("attachment_meta") or []),
            state.get("status") != PENDING_STATUS,
            -int(state.get("views") or 0),
            str(state.get("id")),
        )
    )
    return found


def source_refill(
    db: Supabase,
    *,
    limit: int = 10,
    config: enrich.AttachConfig | None = None,
    dry_run: bool = False,
    today: dt.date | None = None,
    progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """옛 한도로 잘려 저장된 글의 첨부를 다시 받아 전문으로 채운다 — 한 번에 limit 건·시간 예산만큼만.

    저장된 첨부 주소(attachments[].url)만 받는다(게시판을 다시 읽지 않는다). 읽기는 수집과 같은 함수
    (enrich.enrich)다. 상태는 DB 의 attachment_meta(full)에 남으므로 다음 실행이 이어서 한다.
    못 읽은 파일은 meta 의 tries 를 올리며 source.REFILL_TRIES 번까지 다시 시도한다 — 일시적인 내려받기 실패 한 번으로
    잘린 원문이 "전문"으로 굳지 않게. 그만큼 실패한 뒤에야 full=true·ok=false 로 남겨 그만둔다(있던 본문은 그대로 둔다).
    dry_run 이면 받아서 읽어 보기만 하고 DB 에 쓰지 않는다.
    """
    targets = refill_targets(db.program_states(), today=today)
    chosen = targets[:limit] if limit else targets
    rows = db.programs_by_ids([str(state["id"]) for state in chosen])
    programs = [row_to_program(row) for row in rows]
    enrich.enrich(programs, config=config, only_missing=False, progress=progress)
    report: dict[str, Any] = {"filled": [], "failed": [], "retry": [], "errors": [], "dry_run": dry_run}
    for row, program in zip(rows, programs):
        data = program.to_dict()
        if not source.is_full(data):
            continue  # 시간 예산에 걸려 못 읽은 글 — 다음 실행이 읽는다
        # 못 읽은 파일 — DB 에 있던 meta(같은 url, 없으면 같은 name)의 tries 를 이어 받아 올리고, 다 채우기 전에는 full 을 뗀다
        before = [meta for meta in row.get("attachment_meta") or [] if isinstance(meta, dict)]
        for meta in data["attachment_meta"]:
            if meta.get("ok"):
                continue
            old = next((m for m in before if m.get("url") and m.get("url") == meta.get("url")), None) or next(
                (m for m in before if m.get("name") == meta.get("name")), {}
            )
            meta["tries"] = int(old.get("tries") or 0) + 1
            if meta["tries"] < source.REFILL_TRIES:
                meta.pop("full", None)
        done = source.is_full(data)
        read = any(meta.get("ok") for meta in data["attachment_meta"])
        fields: dict[str, Any] = {"attachment_meta": data["attachment_meta"]}
        if read:
            fields.update(attachment_text=data["attachment_text"], attachment_hash=data["attachment_hash"])
        program_id = str(row.get("id") or "")
        try:
            if not dry_run and not db.patch_program(program_id, fields, content_hash=str(row.get("content_hash") or "")):
                continue  # 그사이 원문이 바뀐 글 — 다음 수집·리필이 맡는다
        except Exception as error:  # noqa: BLE001 - 한 건이 실패해도 나머지는 채운다
            report["errors"].append({"id": program_id, "error": f"{type(error).__name__}: {error}"})
            continue
        # filled 전문이 됨 · failed 끝내 못 읽음(그만둠) · retry 못 읽은 파일이 있어 다음 실행이 다시 시도
        report[("filled" if read else "failed") if done else "retry"].append(program_id)
    report["remaining"] = len(targets) - len(report["filled"]) - len(report["failed"])
    return report


def apply_refined(
    rows: Iterable[dict[str, Any]],
    db: Supabase | None,
    *,
    dry_run: bool = False,
    on_error: Callable[[str, str, Exception], None] | None = None,
    on_hold: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, int]:
    counts = {
        "uploaded": 0, "refined": 0, "stale": 0, "missing": 0, "errors": 0, "rejected": 0, "corrected": 0, "kept_ai": 0,
        # 2026-12-31: 규칙 게이트에 걸린 새 자료형 글을 pending 으로 저장해 AI 대기열로 넘긴 건수
        "queued_ai": 0,
    }
    rows = list(rows)
    # 글마다 지금 상태를 먼저 읽는다 — 새 글인지, AI 가 쓴 해설이 있는지에 따라 쓰는 것이 달라진다.
    # 못 읽으면 "새 글을 공개로 올리는" 사고가 날 수 있으므로 여기서 멈춘다(SupabaseError 를 그대로 올린다).
    states: dict[str, dict[str, Any]] = {}
    if db is not None and not dry_run:
        states = {
            str(state.get("id")): state
            for state in db.program_states([str(row.get("id") or "") for row in rows if row.get("id")])
        }

    def _upsert(row: dict[str, Any]) -> None:
        state = states.get(str(row.get("id") or ""))
        payload = upsert_payload(row)
        status = upsert_status(row, state)
        if status is None:
            payload.pop("status", None)
        else:
            payload["status"] = status
        db.upsert_program(payload)
        _sync_category(row, state)

    def _sync_category(row: dict[str, Any], state: dict[str, Any] | None) -> None:
        """분야가 규칙과 달라졌으면 그 칸만 고친다.

        edu_upsert_program 은 본문 지문이 같으면('unchanged') category 를 건드리지 않는다.
        분류 키워드를 고쳐도 이미 들어간 글은 제목·기간이 그대로라 영원히 옛 분야에 남는다
        (2026-12-09: 금성고 기간제교사·시설관리실무사 두 건). 지문이 그대로일 때만 쓰는
        patch_program 으로 분야 칸만 정정한다.
        """
        new_category = str(row.get("category") or "")
        old_category = str((state or {}).get("category") or "")
        if not state or not new_category or not old_category or new_category == old_category:
            return
        db.patch_program(
            str(row.get("id") or ""),
            {"category": new_category},
            content_hash=str(row.get("content_hash") or ""),
        )

    for row in rows:
        state = states.get(str(row.get("id") or ""))
        # 검증을 통과하지 못한 해설은 새 글로는 올리지 않는다 — 사이트가 DB 를 읽으므로 여기서 막으면 공개도 막힌다.
        if not quality.publishable(row.get("guide")):
            guide = row.get("guide") or {}
            # 2026-12-31: 이미 공개돼 AI 해설로 자리 잡은 글은 규칙 초안이 기준에 못 미쳐도 '보류' 가 아니다 —
            #   해설을 덮지 않고 그대로 둔다. 매일 다시 수집되는 같은 글이 보류로 잡히던 것을 없앤다
            #   (cbe_labor:1581361 · goegn_help:1413770 — 12-12 공개 뒤 매일 반려).
            if is_ai(state):
                counts["kept_ai"] += 1
                continue
            # 2026-12-31: 새 자료형(지침·서식) 글이 '적용대상·적용기간을 못 찾음' 하나로만 게이트에 걸렸으면
            #   버리지 않고 pending 으로 저장해 AI 2차 가공 대기열에 넘긴다(공개 아님 — AI 해설이 공개 검사를
            #   통과해야 published). 안전 가드는 quality.material_for_ai 가 정한다.
            #   이미 pending·skipped 로 저장된 같은 글은 다시 쓰지 않고 'AI 대기' 로만 센다(매일 보류로 잡히지 않게).
            if quality.material_for_ai(guide):
                waiting = state is None or str(state.get("status") or "") in (PENDING_STATUS, SKIPPED_STATUS)
                if state is None and db is not None and not dry_run:
                    try:
                        _upsert(row)  # upsert_status(새 글) → status='pending' (화면에 안 나온다)
                        db.apply_refined(refined_payload(row))  # 규칙 초안(doc_type·headline)을 AI 가 읽는다
                    except Exception as error:  # noqa: BLE001 - 한 건이 실패해도 나머지는 본다
                        counts["errors"] += 1
                        if on_error:
                            on_error(str(row.get("id") or ""), "AI 대기 넘김", error)
                        continue
                if waiting:
                    counts["queued_ai"] += 1
                    continue
            counts["rejected"] += 1
            if on_hold:
                on_hold(row)
            # 다만 이미 공개된 글은 옛 해설·함정이 화면에 그대로 남는다. 새 기준에 못 미치더라도 그 칸은 정정한다.
            # DB 에 없는 글은 'missing' 이 돌아와 아무 일도 일어나지 않으므로 새 글 공개 기준은 그대로다.
            # 해설을 실제로 만든 원문이 있어야 쓴다 — 첨부를 못 읽은 채(0자) 만든 해설은 정정이 아니라 퇴행이다
            # (DB 대기열에서 돌 때 첨부 본문이 비어 오는 경우가 있다 — 2026-12-02 확인)
            made_from = int((guide.get("quality") or {}).get("attachment_chars") or 0)
            if made_from < 200 or db is None or dry_run:
                continue
            # 새로 뽑은 절차가 없으면 DB 의 지금 해설을 읽어 옛 절차를 지킨 채 함정만 고친다.
            # 읽지 못했을 때는 옛 절차를 지울 수 있으므로 함정 칸만 보낸다(guide 는 건드리지 않는다).
            previous: dict[str, Any] = {}
            include_guide = has_practice(guide)
            if not include_guide:
                try:
                    previous = dict((db.program_guide(str(row.get("id") or "")) or {}).get("guide") or {})
                    include_guide = True
                except Exception:  # noqa: BLE001 - 읽기 실패는 치명적이지 않다(함정 칸만 정정)
                    previous = {}
            try:
                result = db.apply_refined(
                    correction_payload(row, previous_guide=previous, include_guide=include_guide)
                )
                if result == "stale":
                    # 본문이 바뀐 글 — 메타를 먼저 맞춘 뒤(guide 는 upsert 가 건드리지 않는다) 다시 해설을 쓴다
                    _upsert(row)
                    result = db.apply_refined(
                        correction_payload(row, previous_guide=previous, include_guide=include_guide)
                    )
            except Exception as error:  # noqa: BLE001 - 호출부에서 요약해 보고한다
                counts["errors"] += 1
                if on_error:
                    on_error(str(row.get("id") or ""), "정정", error)
                continue
            if result == "applied":
                counts["corrected"] += 1
            continue
        if dry_run or db is None:
            counts["uploaded"] += 1
            counts["refined"] += 1
            continue
        try:
            _upsert(row)
            if is_ai(state):
                # AI 가 쓴 해설을 규칙 초안으로 덮어쓰지 않는다. 원문이 바뀌었으면 AI 대기열에 다시 오른다.
                counts["uploaded"] += 1
                counts["kept_ai"] += 1
                continue
            result = db.apply_refined(refined_payload(row))
        except Exception as error:  # noqa: BLE001 - 호출부에서 요약해 보고한다
            counts["errors"] += 1
            if on_error:
                on_error(str(row.get("id") or ""), "반영", error)
            continue
        counts["uploaded"] += 1
        if result == "applied":
            counts["refined"] += 1
        elif result == "stale":
            counts["stale"] += 1
        else:
            counts["missing"] += 1
    return counts
