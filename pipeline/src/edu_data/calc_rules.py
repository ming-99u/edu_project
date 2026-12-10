"""맞춤형복지 계산기 기준값 — 교육청 지침 글에서 배정 점수를 뽑아 DB(edu_calc_rules)에 남긴다.

왜 필요한가
  화면 계산기(web/lib/calc-welfare.ts)의 17개 교육청 값은 사람이 지침에서 옮겨 적은 상수다.
  교육청이 지침을 고쳐도 아무도 그 파일을 고치지 않으면 계산기는 옛 값을 계속 자신 있게 보여 준다.
  그래서 수집 파이프라인이 **맞춤형복지 지침 글을 읽을 때마다** 배정 점수를 뽑아 DB 에 남기고,
  화면은 DB 값(있으면) → 코드 기본값(없으면) 순서로 쓴다(pipeline/sql/004_calc_rules.sql).

어떻게 동일하게 도나
  규칙(정규식)만 쓴다 — 키도 AI 도 필요 없다. 매일 워크플로(daily-collect.yml), 07:00 스케줄 작업,
  사람이 손으로 돌리는 명령이 모두 같은 입력에 같은 결과를 낸다:
      python -m edu_data calc-rules --in data/programs.json --db
  `collect` 는 `--calc-out data/calc_rules.json` 으로 탐지 결과를 함께 남긴다.
  저장되는 attachment_text 는 전문이지만, 탐지는 예전과 같은 분량(앞 8,000자 — models.RULE_CHARS)만 본다.

어떻게 안전하게 쓰나
  * 뽑는 칸: 기본 / 근속(일괄연차·일괄점수·년당·상한) / 가족(배우자·직계존속·자녀1·2·3+) /
    추가(신규임용·저경력·건강검진). 못 찾은 칸은 payload 에 넣지 않는다 — 화면은 코드 기본값을 유지한다.
  * 한 교육청 값을 **통째로**(기본 + 배우자 + 직계존속 + 첫째 자녀) 뽑고, 지금 적용 중인 값보다
    새 연도일 때만 `applied` 로 쓴다. 그 밖은 `pending` 후보로 남긴다:
      - 절반만 뽑힌 지침(예: 교육공무직 운영계획은 기본점수만 있다)
      - 교육공무직 전용 지침(기본 650점 같은 값 — 공무원·교원 계산기에 쓰면 틀린다)
      - 같은 연도인데 지금 값과 숫자가 다른 지침(사람이 확인해야 한다)
  * 근거를 남긴다 — 어느 글(source_program_id·source_label·source_url)의 몇 년 지침인지.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any, Iterable

from .models import rule_text

KIND = "welfare"
DEFAULT_UPDATED_BY = "pipeline"

# 17개 시·도 표기 (sources.EDU_REGIONS 와 같다)
REGIONS = (
    "서울", "경기", "인천", "부산", "대구", "광주", "대전", "울산", "세종",
    "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주",
)

# 화면(WelfareOffice)이 받는 숫자의 그럴듯한 범위 — 벗어나면 표·다른 항목을 잘못 집은 것으로 본다
_RANGE = {
    "base": (200, 5000),
    "spouse": (10, 1000),
    "ascendant": (10, 1000),
    "child1": (10, 1000),
    "child2": (10, 1000),
    "child3plus": (10, 3000),
    "flat": (0, 2000),
    "flatYears": (0, 30),
    "perYearAfter": (1, 100),
    "max": (30, 2000),
    "newHire": (1, 1000),
    "lowCareer": (1, 5000),
    "health": (10, 2000),
}

_WELFARE_HINT = re.compile(r"맞춤형\s*복지|복지\s*점수")
_STAFF_ONLY = re.compile(r"교육공무직|교육공무직원")
_PUBLIC_SERVANT = re.compile(r"공무원|기간제\s*교원|교원")
_YEAR = re.compile(r"(20[0-9]{2})\s*년")

# ── 값 뽑기 ──────────────────────────────────────────────────
_BASE = (
    re.compile(r"기본\s*복지\s*점수[^0-9]{0,60}?([0-9][0-9,]{2,4})\s*점"),
    re.compile(r"기본\s*점수[^0-9]{0,40}?([0-9][0-9,]{2,4})\s*점"),
    re.compile(r"([0-9][0-9,]{2,4})\s*점\s*(?:을|를|으로)?\s*일률"),
    re.compile(r"일률(?:적|적으로|로)?\s*(?:배정\s*)?([0-9][0-9,]{2,4})\s*점"),
)
_FLAT = (
    re.compile(r"([0-9]{1,2})\s*[~∼\-]\s*([0-9]{1,2})\s*년\s*차?[^0-9\n]{0,10}?일괄\s*([0-9][0-9,]{1,4})\s*점"),
    re.compile(r"([0-9]{1,2})\s*년(?:차)?까지[^0-9\n]{0,12}?일괄\s*([0-9][0-9,]{1,4})\s*점"),
)
_PER_YEAR = (
    re.compile(r"([0-9]{1,2})\s*년차부터[^0-9\n]{0,10}?([0-9][0-9,]{1,3})\s*점씩"),
    re.compile(r"1\s*년\s*(?:근속\s*)?(?:당|마다)[^0-9\n]{0,8}?([0-9][0-9,]{1,3})\s*점"),
    re.compile(r"년\s*(?:근속)?\s*당\s*([0-9][0-9,]{1,3})\s*점"),
)
_MAX = (
    re.compile(r"최고\s*([0-9]{1,2})\s*년까지\s*([0-9][0-9,]{2,4})\s*점"),
    re.compile(r"최대\s*([0-9]{1,2})\s*년까지\s*([0-9][0-9,]{2,4})\s*점"),
    re.compile(r"최고\s*([0-9][0-9,]{2,4})\s*점"),
    re.compile(r"최대\s*([0-9][0-9,]{2,4})\s*점"),
)
_SPOUSE = re.compile(r"배우자[^0-9\n]{0,10}?([0-9][0-9,]{1,3})\s*점")
_ASCENDANT = (
    re.compile(r"직계\s*존속[^0-9\n]{0,12}?(?:1\s*인당\s*)?([0-9][0-9,]{1,3})\s*점"),
    re.compile(r"(?:부양\s*가족|부모|직계\s*존비속)[^0-9\n]{0,20}?(?:1\s*인당\s*)?([0-9][0-9,]{1,3})\s*점"),
)
_CHILD1 = (
    re.compile(r"자녀[^0-9\n]{0,10}?첫째[^0-9\n]{0,8}?([0-9][0-9,]{1,3})\s*점"),
    re.compile(r"첫째(?:\s*자녀)?[^0-9\n]{0,8}?([0-9][0-9,]{1,3})\s*점"),
)
_CHILD2 = re.compile(r"둘째(?:\s*자녀)?[^0-9\n]{0,8}?([0-9][0-9,]{1,3})\s*점")
_CHILD3 = re.compile(r"셋째(?:\s*자녀)?[^0-9\n]{0,12}?(?:1\s*인당\s*)?([0-9][0-9,]{1,3})\s*점")
_NEW_HIRE = re.compile(r"(?:신규\s*임용|신규\s*입직|입사\s*축하)[^0-9\n]{0,14}?([0-9][0-9,]{1,4})\s*(?:점|P|p|포인트)")
_LOW_CAREER = re.compile(r"저\s*경력[^0-9\n]{0,12}?([0-9][0-9,]{1,4})\s*(?:점|P|p|포인트)")
_HEALTH = re.compile(r"건강\s*검진[^0-9\n]{0,24}?([0-9][0-9,]{2,3})\s*점")
_MAX_DEPENDENTS = re.compile(r"배우자[^0-9\n]{0,20}?([0-9]{1,2})\s*인\s*(?:이내|까지|초과)")


def _num(raw: str) -> int:
    return int(raw.replace(",", "").strip())


def _fits(field: str, value: int | None) -> bool:
    if value is None:
        return False
    low, high = _RANGE[field]
    return low <= value <= high


def _first(patterns: Iterable[re.Pattern[str]], text: str, group: int = 1) -> re.Match[str] | None:
    """문서에서 가장 앞에 나온 일치 — 표·요약이 아니라 본문 설명을 먼저 집는다."""
    best: re.Match[str] | None = None
    for pattern in patterns:
        found = pattern.search(text)
        if found and (best is None or found.start() < best.start()):
            best = found
    return best


def _flat_rule(text: str) -> dict[str, int]:
    """근속 일괄 구간 — `0~10년차 일괄 100점` / `10년까지 일괄 100점`."""
    matches: list[tuple[int, re.Match[str]]] = []
    for pattern in _FLAT:
        found = pattern.search(text)
        if found:
            matches.append((found.start(), found))
    for _, found in sorted(matches, key=lambda item: item[0]):
        if found.re.groups >= 3:
            start, end, points = _num(found.group(1)), _num(found.group(2)), _num(found.group(3))
        else:
            start, end, points = 0, _num(found.group(1)), _num(found.group(2))
        if start == 0 and _fits("flatYears", end) and _fits("flat", points):
            return {"flatYears": end, "flat": points}
    return {}


def _pick(field: str, patterns: Iterable[re.Pattern[str]], text: str) -> int | None:
    match = _first(patterns, text)
    if not match:
        return None
    # 두 값을 주는 패턴(`11년차부터 10점씩`)은 마지막 그룹이 점수다
    value = _num(match.group(match.re.groups))
    return value if _fits(field, value) else None


def _year_of(row: dict[str, Any]) -> int | None:
    name = str(row.get("name") or "")
    found = _YEAR.search(name)
    if found:
        return int(found.group(1))
    found = _YEAR.search(str(row.get("summary") or "") + " " + str(row.get("attachment_text") or "")[:400])
    if found:
        return int(found.group(1))
    posted = str(row.get("posted_at") or "")
    return int(posted[:4]) if len(posted) >= 4 and posted[:4].isdigit() else None


def _code_of(row: dict[str, Any]) -> str | None:
    code = str(row.get("region") or "").strip()
    return code if code in REGIONS else None


def extract(row: dict[str, Any]) -> dict[str, Any]:
    """글 하나에서 배정 점수를 뽑는다 — 못 찾은 칸은 결과에 없다."""
    text = "\n".join(
        part
        for part in (
            str(row.get("name") or ""),
            str(row.get("summary") or ""),
            str(row.get("attachment_text") or ""),
            str(row.get("practice_text") or ""),
        )
        if part
    )
    found: dict[str, Any] = {}

    base = _pick("base", _BASE, text)
    if base is not None:
        found["base"] = base

    seniority: dict[str, int] = {}
    seniority.update(_flat_rule(text))
    per_year = _pick("perYearAfter", _PER_YEAR, text)
    if per_year is not None:
        seniority["perYearAfter"] = per_year
        # 구간 없이 "1년당 N점"만 적은 지침은 일괄 구간이 없다는 뜻이다(0년 일괄 0점)
        seniority.setdefault("flatYears", 0)
        seniority.setdefault("flat", 0)
    max_points = _first(_MAX, text)
    if max_points:
        # (연수, 점수) 두 값을 주는 패턴과 점수만 주는 패턴이 섞여 있다
        if max_points.re.groups >= 2:
            cap = _num(max_points.group(2))
        else:
            cap = _num(max_points.group(1))
        if _fits("max", cap):
            seniority["max"] = cap
    if seniority:
        found["seniority"] = seniority

    family: dict[str, int] = {}
    for field, patterns in (
        ("spouse", (_SPOUSE,)),
        ("ascendant", _ASCENDANT),
        ("child1", _CHILD1),
        ("child2", (_CHILD2,)),
        ("child3plus", (_CHILD3,)),
    ):
        value = _pick(field, patterns, text)
        if value is not None:
            family[field] = value
    dependents = _MAX_DEPENDENTS.search(text)
    if dependents:
        count = _num(dependents.group(1))
        if 1 <= count <= 10:
            family["maxDependents"] = count
    if family:
        found["family"] = family

    extra: dict[str, Any] = {}
    new_hire = _pick("newHire", (_NEW_HIRE,), text)
    if new_hire is not None:
        extra["newHire"] = new_hire
    low_career = _pick("lowCareer", (_LOW_CAREER,), text)
    if low_career is not None:
        extra["lowCareer"] = {1: low_career, 2: low_career, 3: low_career, 4: low_career, 5: low_career}
    health = _pick("health", (_HEALTH,), text)
    if health is not None:
        extra["health"] = health
    if extra:
        found["extra"] = extra
    return found


def _is_welfare_post(row: dict[str, Any], values: dict[str, Any]) -> bool:
    """맞춤형복지 지침 글인가 — 배정 점수를 뽑았고, 제목·본문이 맞춤형복지·복지점수를 말해야 한다."""
    if not values.get("base"):
        return False
    head = str(row.get("name") or "") + "\n" + str(row.get("attachment_text") or "")[:600]
    return bool(_WELFARE_HINT.search(head))


def _is_staff_only(row: dict[str, Any]) -> bool:
    """교육공무직 전용 지침인가 — 공무원·교원 계산기에 그 값을 쓰면 틀린다."""
    name = str(row.get("name") or "")
    if _PUBLIC_SERVANT.search(name):
        return False
    return bool(_STAFF_ONLY.search(name))


def _complete(values: dict[str, Any]) -> bool:
    """한 교육청 값을 통째로 뽑았는가 — 계산기 화면이 그대로 그릴 수 있는 최소 조합."""
    family = values.get("family") or {}
    return bool(values.get("base")) and all(family.get(key) for key in ("spouse", "ascendant", "child1"))


def _payload(row: dict[str, Any], values: dict[str, Any], year: int | None) -> dict[str, Any]:
    payload: dict[str, Any] = dict(values)
    payload["verified"] = True
    if year:
        payload["year"] = year
    basis = {
        "label": str(row.get("name") or "교육청 맞춤형복지 지침"),
        "url": str(row.get("url") or row.get("source_url") or ""),
    }
    if basis["url"]:
        payload["basis"] = basis
    return payload


def detect_rows(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """글 목록 → 교육청별 후보 1건. 같은 교육청에 여러 글이면 가장 새 글(게시일·연도)을 쓴다."""
    best: dict[str, dict[str, Any]] = {}
    for row in rows:
        # 전문이 저장돼도 탐지 결과가 달라지지 않게 — 수집 때 보던 분량만 본다
        row = {**row, "attachment_text": rule_text(row.get("attachment_text"))}
        code = _code_of(row)
        if not code:
            continue
        values = extract(row)
        if not _is_welfare_post(row, values):
            continue
        year = _year_of(row)
        if year is None:
            continue
        candidate = {
            "kind": KIND,
            "code": code,
            "payload": _payload(row, values, year),
            "year": year,
            "verified": True,
            "source_program_id": str(row.get("id") or ""),
            "source_label": str(row.get("name") or ""),
            "source_url": str(row.get("url") or ""),
            "updated_by": DEFAULT_UPDATED_BY,
            "complete": _complete(values),
            "staff_only": _is_staff_only(row),
            "filled": sorted(values),
            "posted_at": str(row.get("posted_at") or ""),
            "detected_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        }
        previous = best.get(code)
        # 같은 날 올라온 교육공무직 전용 지침과 공무원 지침은 공무원·교원 쪽을 쓴다
        rank = (candidate["posted_at"], candidate["year"], 0 if candidate["staff_only"] else 1)
        if previous is None or rank > (previous["posted_at"], previous["year"], 0 if previous["staff_only"] else 1):
            best[code] = candidate
    return [best[code] for code in sorted(best)]


def plan(candidates: Iterable[dict[str, Any]], applied: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """후보 → status(applied|pending) 결정. applied 는 지금 값을 덮어쓸 수 있는 경우뿐이다.

    applied 규칙 (모두 만족해야 한다)
      · 값을 통째로 뽑았다 (complete)
      · 교육공무직 전용 지침이 아니다
      · 지금 적용 중인 값보다 새 연도이거나, 같은 연도인데 숫자가 같다
    나머지는 pending — 화면에 나가지 않고 사람이 확인한다.
    """
    out: list[dict[str, Any]] = []
    for candidate in candidates:
        current = applied.get(candidate["code"]) or {}
        current_year = int(current.get("year") or 0)
        same_values = (current.get("payload") or {}) == candidate["payload"]
        if not candidate["complete"]:
            candidate.update(status="pending", reason=f"값이 일부만 확인됨({', '.join(candidate['filled'])}) — 사람 확인 필요")
        elif candidate["staff_only"]:
            candidate.update(status="pending", reason="교육공무직 전용 지침 — 공무원·교원 계산기에는 적용하지 않음")
        elif candidate["year"] < current_year:
            candidate.update(status="pending", reason=f"지금 적용 중인 {current_year}년 지침보다 오래된 글")
        elif candidate["year"] == current_year and current and not same_values:
            candidate.update(status="pending", reason=f"{current_year}년 값이 지금 적용값과 달라 사람 확인 필요")
        else:
            candidate.update(status="applied", reason=f"{candidate['year']}년 지침에서 배정 점수 전체를 확인해 적용")
        out.append(candidate)
    return out


def apply_candidates(
    candidates: Iterable[dict[str, Any]],
    db: Any,
    *,
    dry_run: bool = False,
    log: Any = print,
) -> dict[str, int]:
    """후보를 DB(edu_upsert_calc_rule)에 쓴다 — 같은 입력이면 'unchanged'."""
    counts = {"inserted": 0, "updated": 0, "unchanged": 0, "missing": 0, "applied": 0, "pending": 0, "errors": 0}
    for candidate in candidates:
        label = f"{candidate['code']} {candidate['year']}"
        if dry_run or db is None:
            counts[candidate["status"]] += 1
            log(f"  · {label} [{candidate['status']}] {candidate['reason']}")
            continue
        try:
            result = db.upsert_calc_rule(
                {
                    "kind": candidate.get("kind") or KIND,
                    "code": candidate["code"],
                    "status": candidate["status"],
                    "payload": candidate["payload"],
                    "year": candidate.get("year"),
                    "verified": bool(candidate.get("verified")),
                    "source_program_id": candidate.get("source_program_id") or "",
                    "source_label": candidate.get("source_label") or "",
                    "source_url": candidate.get("source_url") or "",
                    "updated_by": candidate.get("updated_by") or DEFAULT_UPDATED_BY,
                }
            )
        except Exception as error:  # noqa: BLE001 - 한 교육청이 실패해도 나머지는 쓴다
            counts["errors"] += 1
            log(f"  ! {label} 쓰기 실패: {type(error).__name__}: {error}")
            continue
        if result in counts:
            counts[result] += 1
        else:
            counts["unchanged"] += 1
        counts[candidate["status"]] += 1
        log(f"  · {label} [{candidate['status']}/{result}] {candidate['reason']}")
    return counts
