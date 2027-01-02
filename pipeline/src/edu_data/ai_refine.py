"""AI 2차 가공 — 피클(대기열 JSON)과 Claude(MCP)가 **같이 쓰는 한 곳**.

  queue(db)             가공할 글 + 규칙 + 초안 + 원문 조각 → 피클: `ai-export` 가 파일로 / Claude: MCP `refine_next`
  source_part(db, …)    응답에 다 못 실은 원문 조각 하나     → Claude: MCP `refine_source` (파일 경로는 조각이 전부 실려 온다)
  apply(db, payload)    AI 가 쓴 해설 검사·반영·공개         ← 피클: `ai-apply` 가 파일에서 / Claude: MCP `refine_save`

두 경로는 이 함수들만 부른다. 고를 글·규칙·검사·공개 조건을 고칠 때는 **여기만** 고치면 양쪽이 같이 바뀐다
(cli.py·mcp_server.py 에 가공 판단을 넣지 않는다 — tests/test_ai_refine.py 가 지킨다).

원문(첨부 전문)은 자르지 않고 조각(source.PART_CHARS)으로 나눠 싣는다. AI 는 조각을 끝까지 읽고 조각마다
받은 확인표(receipt)를 `receipts` 로 돌려준다 — 모자라면 반영하지 않는다. 한 묶음은 원문 글자 수 예산
(BUDGET_CHARS)만큼만 담고, 반영된 글은 대기열에서 빠지므로 언제 멈춰도 다음 묶음이 이어서 돈다.

새 글은 수집 때 status='pending'(화면에 안 나온다)으로 들어가고, AI 가 쓴 해설이 공개 검사(quality)를
통과해야 'published' 가 된다. 규칙으로 만든 해설(refine.py)은 AI 가 읽는 초안(draft)이다.
"""

from __future__ import annotations

import datetime as dt
import re
import urllib.parse
from typing import Any

from . import config, indexnow, normalize, pipeline, quality, refine, source
from .pipeline import AI, PENDING_STATUS, SKIPPED_STATUS

QUEUE_SCHEMA = "edu-data/refine-queue@2"
READY_SCHEMA = "edu-data/refined-ready@1"
VISIBLE = ("published", "draft")
# AI 가공 대기열에 올릴 최소 첨부 본문 길이.
#   goegn_help:1413770·1413768(2026-12-08) 은 첨부에서 글자를 하나도 읽지 못한 글이라
#   AI 가 쓸 재료가 없다. 그대로 올리면 하루 두 칸이 빈 채로 날아가고, 쓴 글도 공개 검사를 못 넘는다.
MIN_QUEUE_ATTACHMENT_CHARS = 50

# 한 글의 원문이 이보다 크면(약관·규정·매뉴얼 전문) 묶음의 **마지막 한 칸**으로만 싣는다 (2026-12-15).
# 15만 자짜리 한 글이 300k 예산의 절반을 먼저 쓰고 뒤의 짧은 공고들을 밀어내면, 그날 새 공고가 공개되지 못한다.
MAX_ITEM_CHARS = 120_000

BUDGET_CHARS = 300_000  # 한 묶음에 싣는 원문 글자 수 예산
INLINE_CHARS = 20_000  # MCP 응답 하나에 바로 싣는 원문 글자 수 — 나머지 조각은 source_part 로 받는다

# AI 가 쓰는 칸. 그 밖의 칸(서식 링크 forms·출처 sources·글 유형 doc_type …)은 초안 값을 그대로 둔다.
AI_KEYS = ("headline", "quick", "checklist", "documents", "mistakes", "faq", "attachment_summary", "practice")

SPEC = """\
글마다 아래 모양으로 돌려준다. id·content_hash 는 받은 값을 그대로 단다(그사이 원문이 바뀐 글을 덮어쓰지 않게).

  {"id": "...", "content_hash": "...", "receipts": ["읽은 조각의 확인표", "…"],
   "summary": "(선택) 목록 카드에 나가는 2~3문장 요약",
   "guide": {
     "headline": "한 줄 요약 — 120자 이내, HTML·마크다운 없이",
     "quick": {"who": "누가", "amount": "얼마", "when": "언제", "where": "어디서"},   // 원문에 없는 칸은 뺀다
     "checklist": ["대상 확인 질문 …"],        // 최대 5
     "documents": ["준비서류 …"],              // 최대 10
     "mistakes": ["놓치기 쉬운 점 …"],          // 최대 5 · 한 항목 80자 이내 한 문장
     "faq": [{"q": "…", "a": "…"}],
     "attachment_summary": "첨부 핵심 요약 400자 이내",
     "practice": {"approvalPath": "school|office|system|mixed|unknown", "approvalNote": "…",
                  "steps": [{"n": 1, "actor": "신청자", "action": "…", "system": "NEIS", "note": "…"}],
                  "docs": [{"name": "…", "form": "붙임3", "when": "항상"}],
                  "basis": [{"quote": "원문 문장 그대로", "from": "어느 첨부"}], "confidence": "high|low"}
   }}

- guide 에는 위 칸만 쓴다. 안 쓴 칸은 초안(draft) 값이 그대로 남는다.
- 원문은 source_parts 를 1번부터 끝까지 **전부** 읽는다. 조각마다 자격·제외·금액·일정·서류·절차·주의를 메모하고,
  다 읽은 뒤 합쳐서 쓴다. text 가 없는 조각({"n": k})은 refine_source(id, k) 로 받는다.
- 뒤 조각(별표·붙임·정정)이 앞과 다르면 뒤를 따른다.
- 함정(mistakes)은 한 항목 **80자 이내** 한 문장으로 쓴다 — 카드에서 기한·금액·숫자가 문장 끝에
  밀려 잘리지 않도록 앞말을 줄인다(예: "실제 마감은 12.23. 12:00, 서류는 12.24.까지").
- 원문을 통째로 옮기지 않는다 — 표는 신청자에게 필요한 수치만. 해설 칸·길이 한도는 그대로다.
- 저장할 때 읽은 조각의 확인표(receipt)를 순서대로 receipts 에 넣는다. 하나라도 빠지거나 순서가 다르면 반영되지 않는다
  (source_parts 가 비어 있는 글은 receipts 가 필요 없다).
- 원문(source_parts·url)에 없는 값은 만들지 않는다 — 없는 절차·메뉴 경로·서류 이름을 지어내지 않는다.
  source.files 에 못 읽은 파일(ok: false)이 있으면 그 파일의 내용은 지어내지 않는다.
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
    # 이미 공개된 글은 전문이 채워진 뒤에 다시 쓴다 — 잘린 원문으로 AI 를 돌리지 않는다(source-refill 이 채운다)
    if not source.is_full(state):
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


# ── 구판 지침 (2026-12-15) ──────────────────────────────────
_EDITION_YEAR = re.compile(r"(20\d{2})")


def edition_key(name: str | None) -> tuple[str, int] | None:
    """제목의 '판' — (연도를 뺀 제목, 가장 최근 연도). 연도가 없거나 제목이 너무 짧으면 None."""
    text = normalize.clean(name or "")
    years = _EDITION_YEAR.findall(text)
    if not years:
        return None
    year = max(int(value) for value in years)
    key = re.sub(r"[^0-9A-Za-z가-힣]+", "", _EDITION_YEAR.sub(" ", text))
    return (key, year) if len(key) >= 6 else None


def stale_editions(states: list[dict[str, Any]]) -> set[str]:
    """대기열에서 내릴 지난판 — **같은 소스**에서 연도만 다른 같은 제목의 최신판이 이미 보이는 대기 글 (2026-12-15)
    과, 수정·재공고 새 글이 보이는 더 오래된 같은 공고 (2026-12-19).

    매일 수집은 게시판 1쪽을 읽는다. 2025년판과 2026년판이 함께 올라와 있으면 둘 다 pending 이 되고,
    AI 가 2025년판(점수 650점 같은 구 기준)까지 써서 공개하면 최신판과 어긋난 글이 사이트에 남는다.
    사람이 매번 내리지 않아도 되게, 최신판이 **이미 보이는** 과거 연도판은 대기열에서 빼고 status='skipped' 로 남긴다.
    (제목에 연도가 없거나, 소스를 알 수 없으면 건드리지 않는다 — 다른 교육청의 같은 제목을 구판으로 보지 않게.)
    수정·재공고로 대체된 옛 글은 `superseded_editions` 가 찾고, 대기 중이면 skipped,
    이미 공개된 글이면 expired 로 내린다(queue 가 처리).
    """
    newest: dict[tuple[str, str], int] = {}
    for state in states:
        if str(state.get("status") or "") not in VISIBLE:
            continue
        source = str(state.get("source") or "")
        key = edition_key(state.get("name"))
        if not source or not key:
            continue
        slot = (source, key[0])
        newest[slot] = max(newest.get(slot, 0), key[1])
    stale: set[str] = set()
    for state in states:
        if str(state.get("status") or "") != PENDING_STATUS:
            continue
        source = str(state.get("source") or "")
        key = edition_key(state.get("name"))
        if not source or not key:
            continue
        best = newest.get((source, key[0]))
        if best and best > key[1]:
            stale.add(str(state.get("id") or ""))
    stale.update(superseded_editions(states))
    return stale


# ── 수정·재공고 중복 (2026-12-19) ─────────────────────────────
#   2026-12-19 점검: 상당중학교 `pen_job:1186789`(12-16 공고, 면접 15:30) 와
#   `pen_job:1186907`(12-17 수정, 면접 13:00)이 같은 마감일(12-24)로 둘 다 공개돼,
#   검색·에이전트가 옛 면접 시간을 인용할 수 있었다. 같은 소스·기관·직무·마감일의
#   수정·재공고 새 글이 보이면 그보다 오래된 같은 공고를 내린다.
_AMEND_MARK = re.compile(
    r"\(\s*(?:수정|정정|재공고|재안내)(?:\s*(?:공고|안내))?\s*\)"
    r"|\[\s*(?:수정|정정|재공고|재안내)(?:\s*(?:공고|안내))?\s*\]"
    r"|(?:수정|정정|재공고|재안내)\s*(?:공고|안내)"
)
_ORG_SUFFIXES = ("초등학교", "중학교", "고등학교", "학교", "교육청", "교육지원청", "교육부", "연수원", "도서관")
_JOB_STOP = frozenset(
    "공고 모집 채용 안내 계획 시행 공지 알림 자료 내용 관련 공모 선발 접수 신청 수정 정정 재공고 재안내 "
    "학년도 년도 차 호 제 기타 위 건 등 및 명".split()
)


def _org_tokens(name: str) -> set[str]:
    """제목의 기관 이름 — '상당중학교'·'부산광역시교육청' 처럼 기관 접미로 끝나는 낱말."""
    out: set[str] = set()
    for token in re.findall(r"[가-힣]+", normalize.clean(name or "")):
        if len(token) >= 3 and token.endswith(_ORG_SUFFIXES) and token not in _ORG_SUFFIXES:
            out.add(token)
    return out


def _job_tokens(name: str) -> set[str]:
    """제목에서 기관·일반 공고 낱말을 뺀 직무 낱말."""
    text = _AMEND_MARK.sub(" ", normalize.clean(name or ""))
    org = _org_tokens(text)
    return {
        token
        for token in re.findall(r"[가-힣A-Za-z]+", text)
        if len(token) >= 2 and token not in _JOB_STOP and token not in org
    }


def _similar_job(a: set[str], b: set[str]) -> bool:
    """직무 낱말이 절반 이상 겹치는가 — '자유학기제'~'자유학기' 같은 꼬리 차이도 같은 말로 본다.

    '기간제교사' 하나만 있는 제목도 같은 직무로 보고, '기간제교사(국어)'↔'기간제교사(수학)' 처럼
    과목이 갈리는 별개 공고는 절반 미만으로 걸러 낸다.
    """
    used: set[str] = set()
    matched = 0
    for left in a:
        for right in b:
            if right in used:
                continue
            if left == right or (
                len(left) >= 3 and len(right) >= 3 and (left.startswith(right) or right.startswith(left))
            ):
                matched += 1
                used.add(right)
                break
    if not matched:
        return False
    union = len(a) + len(b) - matched
    return matched * 2 >= union


def _id_number(state: dict[str, Any]) -> int:
    match = re.search(r"(\d+)$", str(state.get("id") or ""))
    return int(match.group(1)) if match else 0


def _is_newer(new: dict[str, Any], old: dict[str, Any]) -> bool:
    new_posted = str(new.get("posted_at") or "")
    old_posted = str(old.get("posted_at") or "")
    if new_posted and old_posted and new_posted != old_posted:
        return new_posted > old_posted
    return _id_number(new) > _id_number(old)


def superseded_editions(states: list[dict[str, Any]]) -> dict[str, str]:
    """수정·재공고 새 글이 보이면 그보다 오래된 같은 공고 — {내릴 글 id: 새 글 id}."""
    visible = [state for state in states if str(state.get("status") or "") in VISIBLE]
    amended = [state for state in visible if _AMEND_MARK.search(str(state.get("name") or ""))]
    if not amended:
        return {}
    superseded: dict[str, str] = {}
    for old in states:
        old_id = str(old.get("id") or "")
        if not old_id or str(old.get("status") or "") not in (*VISIBLE, PENDING_STATUS):
            continue
        old_name = str(old.get("name") or "")
        old_source = str(old.get("source") or "")
        old_end = str(old.get("apply_end") or "")
        old_org = _org_tokens(old_name)
        old_jobs = _job_tokens(old_name)
        if not old_source or not old_end or not old_org or not old_jobs:
            continue
        for new in amended:
            new_id = str(new.get("id") or "")
            if new_id == old_id:
                continue
            if str(new.get("source") or "") != old_source:
                continue
            if str(new.get("apply_end") or "") != old_end:
                continue
            new_name = str(new.get("name") or "")
            if not (_org_tokens(new_name) & old_org):
                continue
            if not _similar_job(_job_tokens(new_name), old_jobs):
                continue
            if not _is_newer(new, old):
                continue
            superseded[old_id] = new_id
            break
    return superseded


def _retire_superseded(db: Any, published_rows: list[dict[str, Any]]) -> list[str]:
    """방금 공개한 수정·재공고가 있으면 그보다 오래된 같은 공개 글을 expired 로 내린다."""
    amended = {str(row.get("id") or "") for row in published_rows if _AMEND_MARK.search(str(row.get("name") or ""))}
    if not amended:
        return []
    try:
        states = db.program_states()
    except Exception:  # noqa: BLE001 - 내리지 못해도 반영 결과는 그대로 돌려준다
        return []
    by_id = {str(state.get("id") or ""): state for state in states}
    retired: list[str] = []
    for old_id, new_id in superseded_editions(states).items():
        if new_id not in amended:
            continue
        state = by_id.get(old_id) or {}
        if str(state.get("status") or "") not in VISIBLE:
            continue
        try:
            if db.patch_program(old_id, {"status": "expired"}, content_hash=str(state.get("content_hash") or "")):
                retired.append(old_id)
        except Exception:  # noqa: BLE001
            continue
    return retired


# 첨부에서 읽은 글자가 같은 줄의 반복뿐일 때(워터마크·쪽머리) — 내용이 없는 첨부로 본다 (2026-12-31)
NOISE_MIN_LINES = 5
NOISE_MAX_DISTINCT_LINES = 2
NOISE_MAX_DISTINCT_CHARS = 40


def _noise_only(text: str) -> bool:
    """첨부 글자가 같은 줄(워터마크·쪽머리)의 반복뿐인가 — 읽을 내용이 없다.

    2026-12-31 pen_welfare:1162036: 740KB PDF 에서 워터마크 한 줄("특종보험2팀/이유희/841022B6")만
    22번 나와 439자가 됐다. 그 글자가 50자를 넘어 '원문' 으로 세어지면서 게시판 본문(접수처·청구 방법·
    연락처, 427자)을 가렸다 — AI 가 읽어도 쓸 내용이 없다. 서로 다른 줄 2줄 이하 · 그 글자 합 40자 이하 ·
    5줄 이상일 때만 참으로 본다(진짜 짧은 목록 첨부는 서로 다른 줄이 여러 개라 걸리지 않는다).
    """
    lines = [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("[")]
    if len(lines) < NOISE_MIN_LINES:
        return False
    distinct = set(lines)
    if len(distinct) > NOISE_MAX_DISTINCT_LINES:
        return False
    return sum(len(line) for line in distinct) <= NOISE_MAX_DISTINCT_CHARS


def source_text(row: dict[str, Any]) -> str:
    """AI 에 넘길 원문 — 첨부 전문, 첨부가 사실상 없으면 게시판 본문, 서식만 붙은 글이면 둘 다.

    본문 네 줄이 전부인 공고(초등 시간강사·기간제 채용 등)는 첨부가 비어 있어 예전에는 대기열에서
    빠졌고, 그래서 pending 에 영영 머물렀다(2026-12-13 점검). 첨부가 MIN_QUEUE_ATTACHMENT_CHARS 미만이고
    게시판 본문(extra.body_text)이 상투어를 걷고도 quality.MIN_BODY_CHARS 이상이면 본문을 원문으로 쓴다.

    **서식만 붙은 글**은 본문을 함께 쓴다(2026-12-16 점검). 첨부가 `응시원서 양식` 하나면 첨부 글자가
    50자를 늘 넘어 위 규칙에 걸리지 않고, 그래서 게시판 본문(접수 기간·강사료·접수처)을 통째로 잃었다
    (`pen_job:1186537` — 사람이 DB 로 본문을 다시 메워야 했다). 서식은 빈칸이지 공고 내용이 아니므로,
    읽을 수 있는 첨부가 **모두** 서식류면 본문을 앞에, 첨부를 뒤에 붙여 넘긴다.
    queue_item·source_part·receipt_problem 이 모두 이 함수를 써야 확인표가 어긋나지 않는다.
    """
    text = str(row.get("attachment_text") or "")
    body = _body_text(row)
    if form_only(row) and len(normalize.strip_filler(body)) >= quality.MIN_BODY_CHARS:
        # 본문을 앞에 둔다 — AI 가 기간·금액·접수처를 먼저 읽고, 서식은 서류 목록을 확인하는 데 쓴다
        return f"{body.strip()}\n\n{text.strip()}"
    # 2026-12-31: 워터마크·쪽머리 반복뿐인 첨부 글자는 내용이 없는 첨부로 본다 — 본문이 있으면 본문을 원문으로
    if len(text.strip()) >= MIN_QUEUE_ATTACHMENT_CHARS and not _noise_only(text):
        return text
    if len(normalize.strip_filler(body)) >= quality.MIN_BODY_CHARS:
        return body
    return text


# 서식(양식) 파일 이름 — 빈칸을 채우는 서류이지 공고 내용이 아니다 (2026-12-16).
#   넓게 잡으면 본문이 필요 없는 글까지 원문이 길어지므로 서식임이 분명한 낱말만 둔다
#   (`계획서`·`보고서` 처럼 내용인 문서는 넣지 않는다).
_FORM_FILE = re.compile(
    r"응시원서|지원서|신청서|신청서식|신청\s*양식|서식|양식|동의서|위임장|이력서|자기소개서|추천서|확인서|신청표|접수표|개인정보"
)


def _attachment_names(row: dict[str, Any]) -> list[str]:
    """첨부 파일 이름 — attachments(원문 목록) 먼저, 없으면 attachment_meta."""
    names: list[str] = []
    for key in ("attachments", "attachment_meta"):
        for item in row.get(key) or []:
            if isinstance(item, dict):
                name = str(item.get("name") or "").strip()
                if name:
                    names.append(name)
        if names:
            return names
    return names


def form_only(row: dict[str, Any]) -> bool:
    """읽을 수 있는 첨부가 모두 서식류인가 — 본문을 함께 원문으로 써야 하는 글.

    첨부 이름을 모르면(파일이 없거나 이름이 비면) False — 모르는 채로 규칙을 넓히지 않는다.
    """
    names = _attachment_names(row)
    return bool(names) and all(_FORM_FILE.search(name) for name in names)


def _body_text(row: dict[str, Any]) -> str:
    """게시판 본문 — 표식(extra.body_text) 먼저, 없으면 body_text 칸(005 초안의 칸).

    칸이 생기면 extra 를 읽지 못하는 경로(행 전체를 그대로 넘긴 경우 등)도 본문을 쓴다.
    """
    extra = row.get("extra")
    text = str((extra if isinstance(extra, dict) else {}).get("body_text") or "")
    return text or str(row.get("body_text") or "")


def queue_item(row: dict[str, Any], why: str) -> dict[str, Any]:
    draft = {key: value for key, value in dict(row.get("guide") or {}).items() if key != "quality"}
    text = source_text(row)
    # 본문을 원문으로 쓸 때는 첨부 파일 목록이 원문을 설명하지 않는다. 첨부가 원문에 들어 있으면
    # (서식만 붙은 글은 본문과 함께 들어간다) 파일 목록을 그대로 보여 준다.
    attachment = str(row.get("attachment_text") or "").strip()
    meta = (row.get("attachment_meta") or []) if attachment and attachment in text else []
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
        "attachments": row.get("attachments") or [],
        # 원문 전문 — 조각으로 나눠 싣는다. 조각마다 확인표가 붙고, 저장할 때 receipts 로 돌려받는다.
        "source": source.info(text, meta),
        "source_parts": source.parts(str(row.get("id") or ""), text),
        "draft": draft,
    }


def queue(
    db: Any,
    *,
    limit: int = 20,
    budget_chars: int = BUDGET_CHARS,
    inline_chars: int | None = None,
    today: dt.date | None = None,
) -> dict[str, Any]:
    """AI 가 가공할 글 묶음. 규칙(edu_refine_rules 현재 행)은 부를 때마다 새로 읽는다.

    우선순위대로 담다가 원문 글자 합이 budget_chars 를 넘게 되면 멈춘다(최소 1건은 담는다). limit 은 건수 상한.
    inline_chars 를 주면(MCP) 응답 앞에서부터 그 글자 수까지만 조각 본문·확인표를 싣고 나머지는 {"n": k} 만 —
    source_part 로 받는다. 확인표는 본문과 함께만 나간다.

    원문(source_text: 첨부 전문, 첨부가 없으면 게시판 본문)이 50자 미만인 글은 올리지 않는다 —
    원문이 없는 글은 AI 가 쓸 것이 없다(2026-12-08, 본문형 공고는 2026-12-13부터 올린다).
    대신 그 뒤 순번의 글을 당겨 채운다. 걸러 낸 수는 counts.short 에 남긴다.
    """
    states = db.program_states()
    # 같은 소스의 최신 연도판이 이미 보이는 과거 연도판은 올리지 않는다 — pending 에 쌓이지만 공개되지 않게 내린다.
    # 수정·재공고로 대체된 옛 공개 글은 목록에서 빠지도록 expired 로 내린다(2026-12-19).
    superseded = superseded_editions(states)
    stale = stale_editions(states)
    if stale:
        for state in states:
            program_id = str(state.get("id") or "")
            if program_id not in stale:
                continue
            target = SKIPPED_STATUS if str(state.get("status") or "") == PENDING_STATUS else "expired"
            try:
                db.patch_program(
                    program_id, {"status": target}, content_hash=str(state.get("content_hash") or "")
                )
            except Exception:  # noqa: BLE001, S112 — 한 건이 실패해도 대기열은 계속 만든다
                continue
        states = [state for state in states if str(state.get("id") or "") not in stale]
    found = pick(states, 0, today=today)
    items: list[dict[str, Any]] = []
    used = 0
    short: list[str] = []
    big: list[tuple[dict[str, Any], str]] = []
    for state, why in found:
        if limit and len(items) >= limit:
            break
        # 한 건씩 읽는다 — 행에 첨부 전문이 들어 있어, 예산을 넘는 글까지 한꺼번에 받지 않는다
        rows = db.programs_by_ids([str(state["id"])])
        if not rows:
            continue
        text = source_text(rows[0])
        chars = len(text)
        if len(text.strip()) < MIN_QUEUE_ATTACHMENT_CHARS:
            short.append(str(state["id"]))
            continue
        if chars > MAX_ITEM_CHARS:
            big.append((rows[0], why))  # 큰 원문은 뒤에서 마지막 한 칸으로만
            continue
        if items and used + chars > budget_chars:
            break
        used += chars
        items.append(queue_item(rows[0], why))
    # 약관·규정 전문처럼 한 글이 큰 경우 — 묶음의 **마지막 한 칸**으로만, 한 묶음에 하나까지만 (2026-12-15).
    # 앞의 짧은 글들이 먼저 자리를 잡으므로 큰 글이 그날 공개될 새 공고를 밀어내지 않고,
    # 예산을 넘더라도 이 묶음 끝에서 한 번은 읽혀 영영 차례가 오지 않는 일도 없다.
    if big and not (limit and len(items) >= limit):
        row, why = big[0]
        items.append(queue_item(row, why))
    if inline_chars is not None:
        room = inline_chars
        for item in items:
            for index, part in enumerate(item["source_parts"]):
                if len(part["text"]) > room:
                    room = 0  # 여기서부터는 번호만 — 뒤의 짧은 조각만 골라 싣지 않는다
                    item["source_parts"][index] = {"n": part["n"]}
                else:
                    room -= len(part["text"])
    current = db.refine_rules() or {}
    counts = {key: sum(1 for _, why in found if why == key) for key in _ORDER}
    # 전문이 아직 안 채워져 리필(source-refill)을 기다리는 공개 글 — 채워지면 changed·upgrade 로 대기열에 오른다
    counts["source_pending"] = sum(
        1 for state in pipeline.refill_targets(states, today=today) if state.get("status") in VISIBLE
    )
    return {
        "schema": QUEUE_SCHEMA,
        "generated_at": _now().isoformat(timespec="seconds"),
        "counts": {"exported": len(items), **counts, "short": len(short), "stale_edition": len(stale), "superseded": len(superseded)},
        "rules": {"version": str(current.get("version") or ""), "text": str(current.get("body") or "")},
        "spec": SPEC,
        "items": items,
    }


def source_part(db: Any, program_id: str, n: int) -> dict[str, Any]:
    """원문 조각 하나 — queue(inline_chars=…) 가 번호만 실은 조각을 받는다. {"id","n","of","receipt","text"}"""
    rows = db.programs_by_ids([program_id])
    if not rows:
        raise ValueError(f"글을 찾지 못했습니다: {program_id}")
    found = source.parts(program_id, source_text(rows[0]))
    if not 1 <= n <= len(found):
        raise ValueError(f"조각 번호가 범위를 벗어났습니다: {n} (1~{len(found)})")
    return {"id": program_id, "of": len(found), **found[n - 1]}


def receipt_problem(item: dict[str, Any], row: dict[str, Any]) -> str | None:
    """원문 조각을 끝까지 읽었나 — 지금 DB 전문의 모든 조각 확인표와 순서까지 같아야 한다. 조각이 없으면 검사하지 않는다."""
    expected = [part["receipt"] for part in source.parts(str(row.get("id") or ""), source_text(row))]
    given = item.get("receipts")
    given = [str(value) for value in given] if isinstance(given, list) else []
    if not expected or given == expected:
        return None
    matched = 0
    for a, b in zip(given, expected):
        if a != b:
            break
        matched += 1
    return f"원문을 끝까지 읽지 않음 (확인표 {matched}/{len(expected)})"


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
    # 게시판 본문 길이 — 규칙 가공이 잰 값, 없으면 pipeline.program_to_row 와 같은 방식으로 다시 잰다
    body = int((base.get("quality") or {}).get("body_chars") or len(normalize.strip_filler(_body_text(row))))
    quality.annotate(guide, attachment_chars=chars, body_chars=body)
    if quality.publishable(guide):
        return guide, []
    return guide, list(guide["quality"].get("problems") or ["공개 검사를 통과하지 못함"])


# ── 반영·공개 ───────────────────────────────────────────────
def apply(db: Any, payload: dict[str, Any], *, dry_run: bool = False, now: dt.datetime | None = None) -> dict[str, Any]:
    """AI 가 쓴 결과를 반영한다. 건마다 DB 를 다시 읽어, 원문 지문이 그대로인 글만 쓴다(같은 원문에 두 번 쓰면 나중 것이 남는다)."""
    items = [item for item in payload.get("items") or [] if isinstance(item, dict)]
    skips = [item for item in payload.get("skipped") or [] if isinstance(item, dict)]
    ids = [str(item.get("id") or "") for item in items + skips if item.get("id")]
    rows = {str(row.get("id")): row for row in db.programs_by_ids(ids)} if ids else {}
    report: dict[str, list[Any]] = {
        "applied": [], "published": [], "stale": [], "missing": [], "rejected": [], "skipped": [], "errors": [], "superseded": [],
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
        unread = receipt_problem(item, row)
        if unread:
            report["rejected"].append({"id": program_id, "problems": [unread]})
            continue
        guide, problems = build_guide(item, row, now=now)
        if problems:
            report["rejected"].append({"id": program_id, "problems": problems})
            continue
        # 2026-12-28: 공개 전 빈 요약 가드 — 요약이 비면 카드·/api/programs·/llms.txt 가 빈칸이 된다
        # (goegn_help:1358668 은 AI 가 summary 없이 null 로 써서 유일한 빈 요약 공개 글이 됐다).
        # AI 가 summary 를 안 줬고 기존 요약도 비면 guide(attachment_summary·headline)에서 파생하고,
        # 그래도 비면 새 글(pending)은 공개하지 않는다 — 새 사실은 만들지 않는다.
        # 2027-01-02: 길이만 보던 가드를 보강 — 제목 그대로이거나 "붙임과 같이 알려드립니다." 같은
        # 인사말뿐인 요약은 통과했다(cbe_welfare:1569968·gew_welfare:1200263·cbe_labor:1577436).
        # pipeline.program_to_row 처럼 normalize.tidy_summary 로 상투어·제목 중복을 걷어 내고,
        # 남는 게 없으면 guide 에서 파생한다.
        name = str(row.get("name") or "")
        existing_summary = str(row.get("summary") or "").strip()
        candidate = str(item.get("summary") or "").strip() or existing_summary
        summary = normalize.tidy_summary(candidate, title=name)
        if not summary:
            summary = normalize.summary_from_guide(guide, title=name)
        if row.get("status") == PENDING_STATUS and not summary:
            report["rejected"].append(
                {
                    "id": program_id,
                    "problems": ["요약(summary)이 비어 있음 — AI summary 또는 guide(attachment_summary·headline)에서 파생되지 않아 공개하지 않음"],
                }
            )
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
            if summary and summary != existing_summary:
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
        report["superseded"] = _retire_superseded(db, published_rows)
        result["superseded"] = report["superseded"]
        result["counts"]["superseded"] = len(report["superseded"])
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
