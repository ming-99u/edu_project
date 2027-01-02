"""취소·철회된 공고를 알아본다 — 마감과 같은 처리(status='expired')로 목록·검색에서 내린다.

2026-12-14 점검: 지금까지 내리는 규칙은 **신청 기간이 지난 글**(pipeline.expire_programs)뿐이었다.
교육청이 "…채용 공고 취소 안내"를 올리거나 원공고 제목에 "(취소)"를 붙여도, 사이트는 그 글을
"지금 신청 가능한 자료"로 계속 보여 줬다. 취소된 공고를 보러 온 교직원은 헛걸음한다.

내리는 방식은 마감과 같다 — status='expired'. 행을 지우지 않으므로 상세 주소는 그대로 열리고
(검색·AI 인용 링크가 죽지 않는다), 화면에는 '마감' 안내가 뜬다(웹 lib/program-status.ts 와 같은 값).

## 오탐을 막는 방법

"취소"는 공고를 내리라는 말이 아니라 **안내 문구**에 훨씬 자주 나온다.
  - "응시원서 접수 취소 방법", "취소 수수료는 없습니다", "허위 기재 시 합격 취소",
    "지원을 취소하고자 하는 경우", "취소 여부를 확인"
이런 문장을 보고 공고를 내리면 멀쩡한 채용 공고가 목록에서 사라진다. 그래서 낱말 하나만 보지 않고
  ① 제목이 **이 공고 자체의 취소**를 말하는 형태("…채용 공고 취소", "취소 안내", "[취소] …"),
  ② 본문이 **취소한다고 서술**하는 형태("…채용을 취소합니다", "본 공고는 취소되었습니다", "무기한 연기")
만 잡고, ③ 위 안내 문구(FALSE_POSITIVES)는 **가려서(mask)** 패턴이 걸리지 않게 한다.

이 모듈은 DB·파일을 모른다 — 순수 함수라 테스트가 그대로 부른다(pipeline/tests/test_cancel.py).
"""

from __future__ import annotations

import re

# 이 낱말이 낀 구절은 취소가 아니라 '안내·절차·조건'이다 — 먼저 가려 둔다.
FALSE_POSITIVES = (
    "신청 취소",
    "접수 취소",
    "응시 취소",
    "지원 취소",
    "예약 취소",
    "주문 취소",
    "합격 취소",
    # 제재(징계) 조항 — "채용을 정지 또는 무효로 하며, 합격을 취소합니다"는 공고 자체의 취소가 아니다
    # (2026-12-21: 동성초 사무직원 재공고 pen_job:1186900 이 이 문장 때문에 마감 처리됐다)
    "합격을 취소",
    "임용을 취소",
    # 2027-01-02: 부산가람고 환경실무사 2차(pen_job:1188328) — "제출된 서류내용이 사실과 다를 경우
    # 합격 또는 채용이 취소됩니다." 제재 문장이 취소로 잡혀 살아 있는 공고가 숨겨졌다.
    # '합격 또는'과 '채용이 취소'를 따로 가리면 남은 쪽이 본문 패턴에 다시 걸리므로 이어진 구절째 가린다.
    "합격 또는 채용이 취소",
    "합격 또는 임용이 취소",
    "합격이나 채용이 취소",
    "합격이나 임용이 취소",
    "채용을 정지",
    "무효로 하",
    "부정행위",
    "허위 기재",
    "허위기재",
    "징계",
    "취소 방법",
    "취소 절차",
    "취소 요령",
    "취소 기한",
    "취소 기간",
    "취소 수수료",
    "취소 비용",
    "취소 불가",
    "취소 여부",
    "취소 가능",
    "취소 처리",
    "취소 사유",
    "취소 신청",
    "취소 서류",
    "취소를 원",
    "취소하고자",
    "취소할 수",
    "취소할 경우",
    "취소 시",
    "취소 후",
    "취소되면",
    "취소되지",
    "취소하지",
)

# 제목·본문에서 '이 공고'를 가리키는 말
_OBJECT = "공고|모집|채용|채용시험|시험|접수|선발|교육|연수|행사|사업|프로그램|전형|공모"

# ① 제목 — 이 공고 자체의 취소를 말하는 형태만
_TITLE_PATTERNS = (
    re.compile(r"[\[\(【]\s*(?:취소|철회)\s*[\]\)】]"),
    re.compile(rf"(?:{_OBJECT})[^\n]{{0,15}}?(?:취소|철회)"),
    re.compile(r"(?:취소|철회)\s*(?:안내|공고|알림|통보|결정)"),
    re.compile(r"무기한\s*(?:연기|보류)"),
)

# ② 본문 — 취소한다고 '서술'하는 형태만 (조건·안내 문장은 대개 서술형이 아니다)
_BODY_PATTERNS = (
    re.compile(
        rf"(?:{_OBJECT})[^.\n]{{0,20}}?(?:을|를|이|가|은|는)?\s*"
        r"(?:전면|잠정|최종|일부|무기한)?\s*(?:취소|철회)\s*"
        r"(?:합니다|하였|했습니다|했음|되었|되었습니다|됩니다|한다|하기로|결정|확정)"
    ),
    # "본 공고는 취소되었습니다" · "이 사업 취소" — 문장이 취소를 직접 말한다
    re.compile(r"(?:본|이|해당)\s*(?:공고|사업|모집|채용|전형)[^.\n]{0,10}?(?:취소|철회)"),
    re.compile(r"무기한\s*(?:연기|보류)"),
)

# 제재 문맥 — "부정행위·허위 기재·규정 위반 시 합격 취소·채용 정지" 같은 징계 조항은
# 공고 자체를 취소한다는 말이 아니다. 위 낱말(FALSE_POSITIVES)만으로는 문장 가운데를
# 가로지르는 패턴("채용 … 취소합니다")이 남으므로, 제재 낱말부터 취소·정지·무효까지 한 덩어리로 가린다.
# '사실과 다르'의 활용형(다른·다를·다릅니다)도 같은 제재 문맥이다 — 2027-01-02 pen_job:1188328
# "제출된 서류내용이 사실과 다를 경우 합격 또는 채용이 취소됩니다."가 '다르'만 보던 정규식을 빠져나갔다.
_SANCTION_CONTEXT = re.compile(
    r"(?:부정행위|허위\s*기재|허위|기재\s*내용|사실과\s*다(?:르|른|를|릅)|규정을?\s*위반|징계|해임|면직|파면|정직|감봉|견책)"
    r"[^.\n]{0,60}?"
    r"(?:합격|임용|채용|시험|전형|선발|계약)[^.\n]{0,12}?"
    r"(?:취소|정지|무효)"
    # 앞에 제재 낱말이 없어도 "합격 또는 채용이 취소"는 합격·채용 취소 '조건' 문장이다
    r"|합격\s*(?:또는|이나)\s*(?:채용|임용)[^.\n]{0,8}?(?:취소|정지|무효)"
)

# 본문을 훑는 길이 상한 — 첨부 전문(수십만 자)을 매번 정규식으로 훑지 않는다
MAX_SCAN_CHARS = 20000

_MASK = "·"


def _normalize(text: str | None) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _mask(text: str) -> str:
    """안내 문구(FALSE_POSITIVES)를 같은 길이의 '·' 로 가린다 — 패턴이 그 안에서 걸리지 않게.

    자리(offset)를 그대로 두므로 가린 뒤에도 문장 흐름이 유지된다.
    """
    masked = _SANCTION_CONTEXT.sub(lambda match: _MASK * len(match.group(0)), text)
    for phrase in FALSE_POSITIVES:
        if phrase in masked:
            masked = masked.replace(phrase, _MASK * len(phrase))
    return masked


def detect(title: str | None, *texts: str | None) -> str | None:
    """취소·철회로 봐야 하는 글인가 — 취소로 본 근거(짧은 말) 또는 None.

    title 은 제목(행정 제목), texts 는 요약·본문·첨부 본문이다. 어느 하나라도 취소를 말하면
    (근거, 예: "제목: …공고 취소")를 돌려준다.
    """
    clean_title = _normalize(title)
    if clean_title:
        haystack = _mask(clean_title)
        for pattern in _TITLE_PATTERNS:
            match = pattern.search(haystack)
            if match:
                return f"제목: {match.group(0).strip()[:40]}"

    body = ""
    for text in texts:
        # 첨부 전문(수십만 자)을 정규식으로 통째 훑지 않는다 — 상한만큼만 본다
        piece = _normalize(str(text or "")[:MAX_SCAN_CHARS])
        if not piece:
            continue
        body = f"{body} {piece}" if body else piece
        if len(body) >= MAX_SCAN_CHARS:
            break
    if not body:
        return None
    haystack = _mask(body[:MAX_SCAN_CHARS])
    for pattern in _BODY_PATTERNS:
        match = pattern.search(haystack)
        if match:
            return f"본문: {match.group(0).strip()[:40]}"
    return None


def is_cancelled(title: str | None, *texts: str | None) -> bool:
    return detect(title, *texts) is not None
