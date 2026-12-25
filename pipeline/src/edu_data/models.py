"""수집 결과 하나의 표준 모양 — 사이트가 달라도 같은 필드로 맞춘다.

web(lib/db.ts → programs 테이블)이 읽는 컬럼과 이름을 맞춘다. 필드를 바꾸면 양쪽을 함께 고친다.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any

from . import normalize

# 첨부 본문에서 뽑은 텍스트(전문)의 저장 길이 한도 — 자르려는 값이 아니라 폭주 방지 상한이다.
# 전문은 AI 2차 가공이 조각으로 나눠 끝까지 읽는다(source.py · ai_refine.py).
MAX_ATTACHMENT_CHARS = 600_000

# 규칙 가공(refine·calc_rules·화면 본문)이 읽는 분량 — 전문을 저장하기 전의 한도(8,000자) 그대로다.
# 규칙 초안은 예전과 같은 글자를 보고 같은 결과를 낸다.
RULE_CHARS = 8_000

# 실무 절차(결재선·①②③·⇨ 주변)만 이어 붙인 텍스트의 한도.
# 8,000자 상한이 결재선·청구 절차를 잘라내서(충북 운영계획은 18,065자) 따로 담는다.
# 3,000자로는 긴 지침서 한 권의 앞부분(목차·총칙)에서 예산이 다 차 절차 본문이 빠졌다 —
# 2026-12-06 경기 기간제 맞춤형복지 기준(39,056자)의 `청구 절차`(14,691자 지점)가 잘렸고,
# 6,000자로 늘리자 `청구 절차`·`신청 및 승인` 묶음까지 살아 실무 체크포인트가 채워졌다.
MAX_PRACTICE_CHARS = 6_000


def rule_text(text: object) -> str:
    """규칙 가공에 넘기는 첨부 본문 — 전문에서 앞 RULE_CHARS 만(예전 저장 한도와 같은 모양으로 자른다)."""
    value = str(text or "")
    return value if len(value) <= RULE_CHARS else value[:RULE_CHARS].rstrip() + "…"


@dataclass
class NormalizedProgram:
    """게시글 하나. `source` + `source_id` 가 기본키다(사이트 코드 + 게시글 번호)."""

    source: str
    source_id: str
    name: str
    url: str = ""
    category: str = ""
    subcategory: str = ""
    region: str = "전국"
    provider: str = ""
    agency: str = ""
    contact: str = ""
    target: str = ""
    amount: str = ""
    summary: str = ""
    apply_method: str = ""
    apply_start: str | None = None
    apply_end: str | None = None
    deadline: str | None = None
    status: str = "published"
    views: int = 0
    posted_at: str | None = None
    author: str = ""
    hashtags: list[str] = field(default_factory=list)
    attachments: list[dict[str, str]] = field(default_factory=list)
    # 첨부에서 뽑은 본문 텍스트(전문)와 추출 정보(형식·방법·글자수·주의·full)
    attachment_text: str = ""
    # 첨부 전문(최대 40,000자)에서 절차 표시(①~⑳·⇨·라벨) 주변만 잘라 이어 붙인 텍스트 — 실무 체크포인트 재료
    practice_text: str = ""
    attachment_meta: list[dict[str, Any]] = field(default_factory=list)
    updated_at: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return f"{self.source}:{self.source_id}"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["id"] = self.id
        data["content_hash"] = self.content_hash()
        data["attachment_hash"] = self.attachment_hash()
        if len(data.get("attachment_text") or "") > MAX_ATTACHMENT_CHARS:
            data["attachment_text"] = data["attachment_text"][:MAX_ATTACHMENT_CHARS].rstrip() + "…"
        if len(data.get("practice_text") or "") > MAX_PRACTICE_CHARS:
            data["practice_text"] = data["practice_text"][:MAX_PRACTICE_CHARS].rstrip() + "…"
        # 첨부·본문에서 온 제어문자(\x00)는 DB text 칸이 받지 못한다 — 저장 모양에서 지운다
        return normalize.deep_strip(data)

    def attachment_hash(self) -> str:
        """첨부 본문(전문) 해시 — 첨부가 바뀌면(뒤쪽만 바뀐 정정공고도) 2차 가공을 다시 돌리라는 신호."""
        text = (self.attachment_text or "").strip()
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32] if text else ""

    def content_hash(self) -> str:
        """같은 글을 다시 받아도 같은 값 — 멱등 적재의 기준(원문 제목·본문요약·날짜·주소).

        2026-12-25: 제목은 **원문 제목**(extra.title_raw or name)으로 계산한다.
        화면용으로 다듬은 제목(name, plain_title 결과)이 해시에 들어가면 제목 다듬기 규칙이 바뀌거나
        DB 행을 NormalizedProgram 으로 되돌릴 때(row_to_program — name 이 다듬은 제목) 같은 글의
        해시가 달라져 필요 없는 'changed' 재가공 대기열이 생긴다.
        """
        extra = self.extra if isinstance(self.extra, dict) else {}
        title = str(extra.get("title_raw") or "").strip() or self.name
        payload = json.dumps(
            [title, self.apply_start, self.apply_end, self.deadline, self.summary, self.url],
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]
