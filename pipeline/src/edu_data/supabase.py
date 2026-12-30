"""Supabase REST 클라이언트 — service_role 키로만 쓴다(공개 anon 키로는 쓰기 불가).

  * POST /rest/v1/rpc/edu_upsert_program   — 수집 결과 멱등 적재
  * POST /rest/v1/rpc/edu_apply_refined    — 2차 가공 결과 반영(refined_at 갱신)
  * GET  /rest/v1/edu_refine_queue         — 가공 대기열
  * GET  /rest/v1/edu_programs             — 공개된 글의 지금 해설(정정할 때 옛 절차를 지키려고)

키는 환경변수(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)로만 받고, 오류 메시지에도 넣지 않는다.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from . import config

USER_AGENT = "edu-data/0.1 (+https://edu.mmooaa.com)"


class SupabaseError(RuntimeError):
    pass


class Supabase:
    def __init__(self, url: str, service_key: str, *, timeout: float = 30):
        self.url = url.rstrip("/")
        self._key = service_key
        self.timeout = timeout

    @classmethod
    def from_env(cls) -> "Supabase | None":
        url = config.get("SUPABASE_URL") or config.get("NEXT_PUBLIC_SUPABASE_URL")
        key = config.get("SUPABASE_SERVICE_ROLE_KEY")
        if not url or not key:
            return None
        return cls(url, key)

    # ── 저수준 ────────────────────────────────────────────
    def _request(self, method: str, path: str, payload: Any | None = None, *, prefer: str | None = None) -> Any:
        url = f"{self.url}/rest/v1/{path.lstrip('/')}"
        headers = {
            "apikey": self._key,
            "Authorization": f"Bearer {self._key}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }
        if prefer:
            headers["Prefer"] = prefer
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as error:
            detail = ""
            try:
                detail = error.read().decode("utf-8", errors="replace")[:300]
            except Exception:  # noqa: BLE001
                pass
            raise SupabaseError(f"{method} {self._path(path)} 실패(HTTP {error.code}) {detail}".strip()) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise SupabaseError(f"{method} {self._path(path)} 실패({type(error).__name__})") from error
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw

    @staticmethod
    def _path(path: str) -> str:
        return urllib.parse.urlsplit(path).path

    # ── 쓰기 ──────────────────────────────────────────────
    def upsert_program(self, payload: dict[str, Any]) -> str:
        """멱등 적재 — 'inserted' | 'updated' | 'unchanged'."""
        result = self._request("POST", "rpc/edu_upsert_program", {"payload": payload})
        return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)

    def apply_refined(self, payload: dict[str, Any]) -> str:
        """2차 가공 반영 — 'applied' | 'stale' | 'missing'."""
        result = self._request("POST", "rpc/edu_apply_refined", {"payload": payload})
        return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)

    def rows_without_source_text(self, *, limit: int = 20) -> list[dict[str, Any]]:
        """게시판 상세를 못 읽어 **원문이 빈** 글 — 저장된 주소로 다시 읽을 대상 (2026-12-15).

        본문 칸(body_text)과 첨부 전문(attachment_text)이 모두 비어 있는 대기·공개 글만 본다.
        큰 칸은 select 하지 않는다(주소·이름·지문만) — 다시 읽을 글을 고르는 데는 그걸로 충분하다.
        """
        params = [
            ("select", "id,source,source_id,name,url,status,content_hash,extra,posted_at"),
            ("status", "in.(pending,published,draft)"),
            ("deleted_at", "is.null"),
            ("or", "(body_text.is.null,body_text.eq.)"),
            ("or", "(attachment_text.is.null,attachment_text.eq.)"),
            ("limit", str(int(limit))),
        ]
        rows = self._request("GET", f"edu_programs?{urllib.parse.urlencode(params)}")
        return [row for row in rows or [] if isinstance(row, dict)]

    def expire_programs(self, today: str, *, dry_run: bool = False) -> int:
        """신청 기간이 지난 글을 status='expired' 로 내린다(deleted_at 은 건드리지 않는다 — 상세 주소는 남는다).

        돌려주는 값: 내린(드라이런이면 내릴) 건수. 초안(draft)은 건드리지 않고 공개(published) 글만 본다.
        2026-12-20: apply_end 가 비고 deadline(YYYY-MM-DD)만 있는 글도 마감일이 지났으면 내린다 —
        그 두 행이 published 로 남아 목록 API(61)와 /admin(63) 이 어긋났다.
        2026-12-30: deadline 으로 내리는 대상에서 **자료형(guide.doc_type ∈ material·form)은 뺀다** —
        자료형의 deadline 은 '청구 마감'이라 지났다고 자료를 폐기하는 것이 아니다. 공개로 두면 웹
        `/open` 의 `claimDeadlineOf`/`pastClaim`(청구 마감이 지난 자료)이 기한이 지났음을 밝혀 보여 준다.
        """
        filters = {"apply_end": f"lt.{today}", "status": "eq.published", "deleted_at": "is.null"}
        ids = self._ids_where(filters, cap=5000)
        deadline_ids = self._expired_deadline_ids(today)
        total = ids + deadline_ids
        if not total or dry_run:
            return len(total)
        if ids:
            self._request(
                "PATCH",
                f"edu_programs?{urllib.parse.urlencode(filters)}",
                {"status": "expired"},
                prefer="return=minimal",
            )
        if deadline_ids:
            self._expire_ids(deadline_ids)
        return len(total)

    # 마감 정리에 필요한 칸만 — guide 는 통째로 읽지 않고 doc_type 만 JSON 경로로 꺼낸다(행이 가볍다)
    DEADLINE_SELECT = "id,name,deadline,doc_type:guide->>doc_type"

    def _expired_deadline_ids(self, today: str, *, cap: int = 5000) -> list[str]:
        """apply_end 가 비고 deadline 만 있는 공개 글 중 마감일이 지난 것.

        deadline 은 수집·가공이 적는 YYYY-MM-DD 꼴만 본다("상시"·문구는 건드리지 않는다).
        화면의 isPastEnd(apply_end, deadline) 와 같은 기준을 DB 정리에도 맞춘 것이다.
        2026-12-30: 자료형(지침·서식)은 여기서 빼지 않는다 — 청구 마감이 지난 자료는 웹 `/open` 의
        '청구 마감이 지난 자료' 묶음이 받아야 한다(12-11 화면 설계). 내리면 목록·사이트맵·llms 에서
        통째로 사라져 서울 맞춤형복지 자료가 0건이 됐다.
        """
        filters = {"apply_end": "is.null", "deadline": "not.is.null", "status": "eq.published", "deleted_at": "is.null"}
        out: list[str] = []
        scanned = 0
        while len(out) < cap:
            page = min(1000, cap - len(out))
            query = dict(filters)
            query.update({"select": self.DEADLINE_SELECT, "order": "id", "limit": str(page), "offset": str(scanned)})
            rows = self._request("GET", f"edu_programs?{urllib.parse.urlencode(query)}")
            if not isinstance(rows, list):
                break
            scanned += len(rows)
            for row in rows:
                if not isinstance(row, dict):
                    continue
                if self.keeps_after_deadline(row):
                    continue
                value = str(row.get("deadline") or "").strip()[:10]
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) and value < today:
                    out.append(str(row["id"]))
            if len(rows) < page:
                break
        return out

    @staticmethod
    def keeps_after_deadline(row: dict[str, Any]) -> bool:
        """마감일이 지나도 공개로 두는 글인가 — 자료형(지침·서식).

        자료형의 deadline 은 신청 마감이 아니라 **청구 마감**이다(예: "자율항목 복지점수 청구 마감:
        2026. 12. 15."). 지났다고 자료를 내리면 그 해 기준을 확인하려는 교직원이 찾을 수 없다.
        저장된 guide.doc_type 이 없으면 제목 규칙(refine.doc_kind)으로 판단한다 — 웹
        lib/open-hub.ts 의 isMaterialDoc 과 같은 기준이다.
        """
        from .refine import DOC_FORM, DOC_MATERIAL, doc_kind  # 순환 임포트를 피해 함수 안에서

        kind = str(row.get("doc_type") or "").strip()
        if not kind:
            kind = doc_kind(str(row.get("name") or ""))
        return kind in (DOC_MATERIAL, DOC_FORM)

    def _expire_ids(self, ids: list[str], *, chunk: int = 100) -> int:
        """id 목록을 status='expired' 로 내린다 — 공개(published) 상태인 행만 건드린다."""
        clean = [str(value) for value in (ids or []) if value]
        total = 0
        for start in range(0, len(clean), max(1, chunk)):
            part = clean[start : start + chunk]
            query = "id=in.(" + ",".join(urllib.parse.quote(value, safe="") for value in part) + ")"
            self._request(
                "PATCH",
                f"edu_programs?{query}&status=eq.published&deleted_at=is.null",
                {"status": "expired"},
                prefer="return=minimal",
            )
            total += len(part)
        return total

    def published_program_titles(self, *, cap: int = 5000) -> list[dict[str, Any]]:
        """공개(published) 글의 id·제목·요약만 — 취소·철회 글을 찾는 데 쓴다(2026-12-14).

        본문·첨부는 읽지 않는다 — 공개 글 전부를 훑어도 전송량이 작다.
        """
        out: list[dict[str, Any]] = []
        while len(out) < cap:
            page = min(1000, cap - len(out))
            query = (
                "select=id,name,summary"
                "&status=eq.published"
                "&deleted_at=is.null"
                f"&order=id&limit={page}&offset={len(out)}"
            )
            rows = self._request("GET", f"edu_programs?{query}")
            if not isinstance(rows, list):
                break
            out.extend(row for row in rows if isinstance(row, dict) and row.get("id"))
            if len(rows) < page:
                break
        return out

    def published_program_meta(self, *, cap: int = 5000) -> list[dict[str, Any]]:
        """공개(published) 글의 id·제목·분야·원문 지문 — 분야 재판정(reclassify_published)에 쓴다 (2026-12-27).

        요약·본문·첨부는 읽지 않는다 — 공개 글 전체(약 67행)를 훑어도 전송량이 작다.
        content_hash 는 patch_program 이 그사이 원문이 바뀐 글을 건드리지 않게 하는 조건이다.
        """
        out: list[dict[str, Any]] = []
        while len(out) < cap:
            page = min(1000, cap - len(out))
            query = (
                "select=id,name,category,content_hash"
                "&status=eq.published"
                "&deleted_at=is.null"
                f"&order=id&limit={page}&offset={len(out)}"
            )
            rows = self._request("GET", f"edu_programs?{query}")
            if not isinstance(rows, list):
                break
            out.extend(row for row in rows if isinstance(row, dict) and row.get("id"))
            if len(rows) < page:
                break
        return out

    def mark_cancelled(self, ids: list[str]) -> int:
        """취소·철회된 글을 status='expired' 로 내린다 — 지우지 않는다(상세 주소 유지).

        공개(published) 상태인 행만 밀어 내린다 — 그사이 초안·대기로 바뀈 글은 건드리지 않는다.
        돌려주는 값: 내리라고 넘긴 건수(이미 내려간 글은 아무 일도 안 된다).
        """
        clean = [str(value) for value in ids if value]
        total = 0
        for start in range(0, len(clean), 100):
            chunk = clean[start : start + 100]
            filters = {"id": f"in.({','.join(chunk)})", "status": "eq.published", "deleted_at": "is.null"}
            self._request(
                "PATCH",
                f"edu_programs?{urllib.parse.urlencode(filters, safe='(),.')}",
                {"status": "expired"},
                prefer="return=minimal",
            )
            total += len(chunk)
        return total

    def _ids_where(self, filters: dict[str, str], *, cap: int = 5000) -> list[str]:
        """조건에 맞는 글 id 만 모은다 — PostgREST 1000행 상한을 나눠 받는다."""
        out: list[str] = []
        while len(out) < cap:
            page = min(1000, cap - len(out))
            query = dict(filters)
            query.update({"select": "id", "order": "id", "limit": str(page), "offset": str(len(out))})
            rows = self._request("GET", f"edu_programs?{urllib.parse.urlencode(query)}")
            if not isinstance(rows, list):
                break
            out.extend(str(row["id"]) for row in rows if isinstance(row, dict) and row.get("id"))
            if len(rows) < page:
                break
        return out

    # ── 은퇴한 수집 소스 정리 ─────────────────────────────
    def visible_program_sources(self, *, cap: int = 5000) -> list[dict[str, Any]]:
        """아직 보이는 글(공개·초안)의 id·source·slug — 수집 목록에서 빠진(은퇴) 소스를 찾는 데 쓴다.

        이미 내려간 글(status='expired'·'retired')은 다시 볼 필요가 없어 읽지 않는다.
        """
        out: list[dict[str, Any]] = []
        while len(out) < cap:
            page = min(1000, cap - len(out))
            query = (
                "select=id,source,slug,status"
                "&status=in.(published,draft)"
                "&deleted_at=is.null"
                f"&order=id&limit={page}&offset={len(out)}"
            )
            rows = self._request("GET", f"edu_programs?{query}")
            if not isinstance(rows, list):
                break
            out.extend(row for row in rows if isinstance(row, dict) and row.get("id"))
            if len(rows) < page:
                break
        return out

    def retire_programs(self, ids: list[str], *, chunk: int = 100) -> int:
        """글을 비공개로 내린다(status='retired') — 행은 남고 되돌릴 수 있다.

        공개 RLS 정책(`status in ('published','draft')`)과 화면의 VISIBLE_STATUS 에 없는 값이라
        목록·검색·사이트맵에서 빠지고 상세 주소는 404 가 된다. 지우는 것이 아니다.
        돌려주는 값: 실제로 바뀐 건수.
        """
        clean = [str(value) for value in (ids or []) if value]
        changed = 0
        for start in range(0, len(clean), max(1, chunk)):
            part = clean[start : start + chunk]
            # uuid·슬러그가 섞여도 안전하게 id=in.(…) 을 만든다 — 괄호는 인코딩하지 않는다
            query = "id=in.(" + ",".join(urllib.parse.quote(value, safe="") for value in part) + ")"
            result = self._request(
                "PATCH",
                f"edu_programs?{query}",
                {"status": "retired"},
                prefer="return=representation",
            )
            changed += len(result) if isinstance(result, list) else 0
        return changed

    def upsert_review(self, payload: dict[str, Any]) -> str:
        """후기·팁 1건 적재(003) — 'inserted' | 'updated' | 'unchanged'.

        003_program_reviews.sql 을 실행하지 않은 DB 라면 RPC 가 없어 SupabaseError 가 난다.
        호출부(cli reviews-apply)가 그 오류를 '건너뜀'으로 세고 안내한다.
        """
        result = self._request("POST", "rpc/edu_upsert_review", {"payload": payload})
        return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)

    def review_index(self, limit: int = 2000) -> list[dict[str, Any]]:
        """후기의 원문 키·제목·주제·공고만 — 원문 재사용(②)·제목 중복(③) 검사용.

        표(003)가 없는 DB 에서도 파이프라인이 멈추지 않게 빈 목록으로 돌린다.
        """
        query = urllib.parse.urlencode(
            {
                "select": "id,source_key,headline,topic,program_id,is_hidden",
                "order": "reviewed_at.desc",
                "limit": str(max(1, limit)),
            }
        )
        try:
            rows = self._request("GET", f"edu_program_reviews?{query}")
        except SupabaseError:
            return []
        return rows if isinstance(rows, list) else []

    def reviews(self, limit: int = 2000) -> list[dict[str, Any]]:
        """후기 원문 포함 목록 — 품질 점검·잘못된 팁 정리(service_role 만 읽는다)."""
        query = urllib.parse.urlencode(
            {
                "select": (
                    "id,source_key,program_id,program_name,program_slug,topic,kind,voice,"
                    "headline,body,confidence,source_site,source_title,is_hidden,reviewed_at"
                ),
                "order": "reviewed_at.desc",
                "limit": str(max(1, limit)),
            }
        )
        try:
            rows = self._request("GET", f"edu_program_reviews?{query}")
        except SupabaseError:
            return []
        return rows if isinstance(rows, list) else []

    def hide_reviews(self, ids: list[str]) -> int:
        """후기를 내린다(is_hidden=true) — 지우지 않는다. 왜 내렸는지는 호출부가 기록한다.

        공개 view(`edu_program_reviews_public`)가 is_hidden=false 만 보여 주므로 화면에서는 바로 빠진다.
        되돌리려면 같은 행을 is_hidden=false 로 되돌리면 된다(행 자체는 남는다).
        """
        clean = [value for value in (ids or []) if value]
        if not clean:
            return 0
        # id=in.(a,b) — uuid 는 영문·숫자·하이픈뿐이라 그대로 넣는다(괄호는 인코딩하지 않는다)
        query = "id=in.(" + ",".join(urllib.parse.quote(value, safe="") for value in clean) + ")"
        result = self._request(
            "PATCH",
            f"edu_program_reviews?{query}",
            {"is_hidden": True},
            prefer="return=representation",
        )
        return len(result) if isinstance(result, list) else 0

    def upsert_calc_rule(self, payload: dict[str, Any]) -> str:
        """계산기 기준값 1벌 적재(004) — 'inserted' | 'updated' | 'unchanged' | 'missing'.

        004_calc_rules.sql 을 실행하지 않은 DB 라면 RPC 가 없어 SupabaseError 가 난다.
        호출부(calc-rules --db)가 그 오류를 그대로 보고한다(계산기는 코드 기본값으로 계속 돈다).
        """
        result = self._request("POST", "rpc/edu_upsert_calc_rule", {"payload": payload})
        return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)

    def log_run(self, row: dict[str, Any]) -> None:
        try:
            self._request("POST", "edu_collect_runs", row, prefer="return=minimal")
        except SupabaseError:
            pass  # 실행 기록은 없어도 수집을 막지 않는다

    # ── 소스별 상태 (006_source_status.sql) ─────────────────
    def upsert_source_status(self, row: dict[str, Any]) -> None:
        """소스별 수집 상태 한 줄 — source 가 PK 라 upsert(merge-duplicates)로 덮는다.

        006 SQL 전이면 표가 없어 실패하지만 수집을 막지 않는다(/api/stats·/admin 은 빈 목록으로 처리).
        """
        try:
            self._request(
                "POST",
                "edu_source_status",
                row,
                prefer="resolution=merge-duplicates,return=minimal",
            )
        except SupabaseError:
            pass

    def source_status_of(self, source: str) -> dict[str, Any]:
        """한 소스의 지금 상태 — 실패를 기록할 때 마지막 성공 시각·건수를 지우지 않으려고 먼저 읽는다."""
        query = urllib.parse.urlencode(
            {
                # last_attempt 가 빠져 있으면 cli._record_source_status 의 "같은 날 재시도는 +0" 가드가
                # 늘 빈 값(None)을 받아 하루에 두 번(apply-refined 2회) 불릴 때마다 +2 로 늘었다
                # (2026-12-23: jbe_budget 실제 17일인데 consecutive_failures=20).
                "select": "source,status,last_success,last_count,consecutive_failures,last_attempt",
                "source": f"eq.{source}",
                "limit": "1",
            }
        )
        try:
            rows = self._request("GET", f"edu_source_status?{query}")
        except SupabaseError:
            return {}
        return rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else {}

    # ── 읽기 ──────────────────────────────────────────────
    def pending(self, limit: int = 50) -> list[dict[str, Any]]:
        """가공 대기열 — 해설이 없거나 첨부가 바뀐 글 + **가공 규칙(버전)이 바뀐 글**.

        view(`edu_refine_queue`)는 앞의 두 경우만 본다. 규칙을 고쳐 guide 버전을 올려도
        옛 해설이 그대로 남지 않도록, 버전이 다른 공개 글을 한 번 더 읽어 뒤에 잇는다
        (2026-12-05: 목차 요약·사례 함정을 걷어낸 규칙으로 기존 글을 다시 만들기 위해).
        """
        size = max(1, limit)
        # 어떤 글인지만 먼저 고른다 — 행에는 첨부 전문(attachment_text)이 있어 `select=*` 로 한 번에 읽으면
        # 응답이 수십 MB 가 된다. 전체 행은 맨 끝에 programs_by_ids 가 몇 건씩 나눠 읽는다.
        light = "id,refined_by:guide->>refined_by"
        rows = self._request("GET", f"edu_refine_queue?select={light}&limit={size}")
        out: list[dict[str, Any]] = rows if isinstance(rows, list) else []
        seen = {str(row.get("id")) for row in out if isinstance(row, dict)}
        from .refine import GUIDE_VERSION  # 순환 임포트를 피해 함수 안에서

        try:
            extra_query = urllib.parse.urlencode(
                {
                    "status": "in.(published,draft)",
                    "guide->>version": f"neq.{GUIDE_VERSION}",
                    "limit": str(size),
                }
            )
            extra = self._request("GET", f"edu_programs?select={light}&{extra_query}")
        except SupabaseError:
            extra = []
        for row in extra if isinstance(extra, list) else []:
            if not isinstance(row, dict):
                continue
            row_id = str(row.get("id") or "")
            if not row_id or row_id in seen:
                continue
            seen.add(row_id)
            out.append(row)
            if len(out) >= size:
                break
        # AI 가 쓴 해설은 규칙 가공이 다시 만들지 않는다 — 원문이 바뀐 글은 AI 대기열(ai_refine.queue)이 맡는다
        ids = [str(row.get("id")) for row in out if isinstance(row, dict) and row.get("refined_by") != "ai"][:size]
        by_id = {str(row.get("id")): row for row in self.programs_by_ids(ids)}
        return [by_id[row_id] for row_id in ids if row_id in by_id]

    # ── AI 2차 가공(ai_refine) ────────────────────────────
    # attachments·attachment_meta — 전문이 채워진 글인지(source.is_full) 보는 데 쓴다. 무거운 attachment_text 는 넣지 않는다.
    # name·source — 같은 소스의 지난 연도판(구판)을 가려내는 데 쓴다(2026-12-15). 제목은 짧다.
    STATE_SELECT = (
        "id,slug,status,views,apply_end,posted_at,category,name,source,content_hash,attachment_hash,attachments,attachment_meta,"
        "refined_by:guide->>refined_by,ai_content_hash:guide->>content_hash,ai_attachment_hash:guide->>attachment_hash"
    )

    @staticmethod
    def _id_list(ids: list[str]) -> str:
        # id 는 "소스:글번호" — 괄호는 인코딩하지 않는다(retire_programs 와 같은 방식)
        return "id=in.(" + ",".join(urllib.parse.quote(value, safe="") for value in ids) + ")"

    def program_states(self, ids: list[str] | None = None, *, cap: int = 5000) -> list[dict[str, Any]]:
        """글의 상태만(큰 칸 없이) — 누가 가공했는지(refined_by)와 그때의 원문 지문.

        ids 를 주면 그 글들만, 안 주면 AI 가공 대기(pending)와 보이는 글(published·draft) 전부.
        """
        out: list[dict[str, Any]] = []
        if ids is not None:
            clean = [str(value) for value in ids if value]
            for start in range(0, len(clean), 100):
                query = f"select={self.STATE_SELECT}&{self._id_list(clean[start : start + 100])}"
                rows = self._request("GET", f"edu_programs?{query}")
                out.extend(row for row in rows or [] if isinstance(row, dict))
            return out
        while len(out) < cap:
            page = min(1000, cap - len(out))
            query = (
                f"select={self.STATE_SELECT}&status=in.(pending,published,draft)&deleted_at=is.null"
                f"&order=id&limit={page}&offset={len(out)}"
            )
            rows = self._request("GET", f"edu_programs?{query}")
            if not isinstance(rows, list):
                break
            out.extend(row for row in rows if isinstance(row, dict))
            if len(rows) < page:
                break
        return out

    def programs_by_ids(self, ids: list[str]) -> list[dict[str, Any]]:
        """글 전체 행 — AI 가 읽을 원문·초안을 실어 보내고, 반영 직전에 다시 확인하는 데 쓴다.

        행마다 첨부 전문(최대 600,000자)이 들어 있어 5건씩 나눠 읽는다 — 응답 하나가 몇 MB 를 넘지 않게.
        """
        out: list[dict[str, Any]] = []
        clean = [str(value) for value in ids if value]
        for start in range(0, len(clean), 5):
            rows = self._request("GET", f"edu_programs?select=*&{self._id_list(clean[start : start + 5])}")
            out.extend(row for row in rows or [] if isinstance(row, dict))
        return out

    def patch_program(self, program_id: str, fields: dict[str, Any], *, content_hash: str) -> bool:
        """원문 지문이 그대로일 때만 칸을 고친다(조건부 쓰기) — 그사이 원문이 바뀌었으면 아무것도 안 쓴다."""
        # select=id — 고쳐졌는지만 알면 된다(행 전체를 돌려받으면 첨부 전문이 딸려 온다)
        query = urllib.parse.urlencode({"id": f"eq.{program_id}", "content_hash": f"eq.{content_hash}", "select": "id"})
        result = self._request("PATCH", f"edu_programs?{query}", fields, prefer="return=representation")
        return bool(isinstance(result, list) and result)

    def refine_rules(self) -> dict[str, Any]:
        """운영자가 `/admin/rules` 에서 고친 지금의 2차 가공 규칙(edu_refine_rules).

        본문(body)은 AI 2차 가공의 지침이고, 코드는 그 안의 `- 키: 값` 줄만 읽어
        제목 다듬기·함정 개수 같은 스위치로 쓴다(refine.parse_rules).
        규칙이 없거나 표를 못 읽으면 빈 값 — 가공은 기본 규칙으로 돈다.
        """
        query = urllib.parse.urlencode(
            {"select": "version,body,created_at", "is_current": "is.true", "limit": "1"}
        )
        try:
            rows = self._request("GET", f"edu_refine_rules?{query}")
        except SupabaseError:
            return {}
        if isinstance(rows, list) and rows and isinstance(rows[0], dict):
            return rows[0]
        return {}

    def calc_rules(self, status: str = "applied") -> dict[str, dict[str, Any]]:
        """지금 적용 중인 계산기 기준값 — code → row (004). 표가 없으면 빈 값.

        "새 지침이 지금 값보다 새 연도인가"를 비교하려고 읽는다.
        """
        query = urllib.parse.urlencode({"select": "code,payload,year,verified,status", "status": f"eq.{status}"})
        try:
            rows = self._request("GET", f"edu_calc_rules?{query}")
        except SupabaseError:
            return {}
        if not isinstance(rows, list):
            return {}
        return {str(row.get("code")): row for row in rows if isinstance(row, dict) and row.get("code")}

    def program_guide(self, program_id: str) -> dict[str, Any]:
        """글 하나의 지금 해설·함정 — 공개된 글을 정정할 때 옛 절차를 지키려고 읽는다.

        글 번호만 받아 guide·pitfalls 만 가져온다(attachment_text 같은 큰 칸은 읽지 않는다).
        """
        if not program_id:
            return {}
        query = urllib.parse.urlencode({"select": "id,guide,pitfalls", "id": f"eq.{program_id}", "limit": "1"})
        rows = self._request("GET", f"edu_programs?{query}")
        if isinstance(rows, list) and rows and isinstance(rows[0], dict):
            return rows[0]
        return {}
