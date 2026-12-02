"""Supabase REST 클라이언트 — service_role 키로만 쓴다(공개 anon 키로는 쓰기 불가).

  * POST /rest/v1/rpc/edu_upsert_program   — 수집 결과 멱등 적재
  * POST /rest/v1/rpc/edu_apply_refined    — 2차 가공 결과 반영(refined_at 갱신)
  * GET  /rest/v1/edu_refine_queue         — 가공 대기열
  * GET  /rest/v1/edu_programs             — 공개된 글의 지금 해설(정정할 때 옛 절차를 지키려고)

키는 환경변수(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)로만 받고, 오류 메시지에도 넣지 않는다.
"""

from __future__ import annotations

import json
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

    def upsert_review(self, payload: dict[str, Any]) -> str:
        """후기·팁 1건 적재(003) — 'inserted' | 'updated' | 'unchanged'.

        003_ програм_reviews.sql 을 실행하지 않은 DB 라면 RPC 가 없어 SupabaseError 가 난다.
        호출부(cli reviews-apply)가 그 오류를 '건너뜀'으로 세고 안내한다.
        """
        result = self._request("POST", "rpc/edu_upsert_review", {"payload": payload})
        return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)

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

    # ── 읽기 ──────────────────────────────────────────────
    def pending(self, limit: int = 50) -> list[dict[str, Any]]:
        query = urllib.parse.urlencode({"select": "*", "limit": str(max(1, limit))})
        rows = self._request("GET", f"edu_refine_queue?{query}")
        return rows if isinstance(rows, list) else []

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
