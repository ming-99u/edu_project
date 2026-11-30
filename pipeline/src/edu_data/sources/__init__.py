"""수집 소스 목록 — 실제로 200 OK 와 첨부 추출까지 확인한 게시판만 등록한다.

모두 전자정부 표준프레임워크 기본 게시판(selectNttList.do / selectNttInfo.do)이다.
새 교육청을 붙일 때는 `BoardSource` 한 줄만 추가하면 된다 (어댑터는 그대로).

확인일: 2026-11-30 (목록·상세·첨부 내려받기·HWPX/PDF 텍스트 추출)
"""

from __future__ import annotations

from .egov_board import BoardSource, EgovBoard

SOURCES: dict[str, BoardSource] = {
    "cbe_welfare": BoardSource(
        code="cbe_welfare",
        label="충청북도교육청 노사정책과 맞춤형복지",
        base_url="https://cutis.cbe.go.kr",
        list_path="/dept-23/na/ntt/selectNttList.do",
        bbs_id="1654",
        mi="11230",
        org="충청북도교육청",
        region="충북",
        default_category="맞춤형복지",
        notes="공무원·기간제교원·교육공무직원 맞춤형복지 운영계획, 단체보험 청구 안내",
    ),
    "cbe_labor": BoardSource(
        code="cbe_labor",
        label="충청북도교육청 노사정책과 자료실",
        base_url="https://cutis.cbe.go.kr",
        list_path="/dept-23/na/ntt/selectNttList.do",
        bbs_id="1642",
        mi="11244",
        org="충청북도교육청",
        region="충북",
        default_category="기간제·공무직",
        notes="단체협약 해설, 노무관리매뉴얼, 임금협약",
    ),
    "gew_welfare": BoardSource(
        code="gew_welfare",
        label="경기도교육청교직원복지센터 자료실",
        base_url="https://www.gew.kr",
        list_path="/gew/na/ntt/selectNttList.do",
        bbs_id="6157",
        mi="10790",
        org="경기도교육청교직원복지센터",
        region="경기",
        default_category="맞춤형복지",
        notes="맞춤형복지 업무처리 기준, 단체보험 청구 안내, 시스템 매뉴얼",
    ),
    "pen_welfare": BoardSource(
        code="pen_welfare",
        label="부산광역시교육청 재정과 맞춤형복지업무 자료실",
        base_url="https://www.pen.go.kr",
        list_path="/dep14/na/ntt/selectNttList.do",
        bbs_id="2571",
        mi="31225",
        org="부산광역시교육청",
        region="부산",
        default_category="맞춤형복지",
        notes="맞춤형복지제도 업무처리 지침, 단체보험 청구 서식",
    ),
    "goe_press": BoardSource(
        code="goe_press",
        label="경기도교육청 보도자료",
        base_url="https://www.goe.go.kr",
        list_path="/goe/na/ntt/selectNttList.do",
        bbs_id="1922",
        mi="10102",
        org="경기도교육청",
        region="경기",
        default_category="제휴·생활",
        notes="복무·수당·복지 정책 보도자료 — 제목에 교직원 주제어가 있는 글만",
        title_keywords=("복지", "복무", "수당", "휴가", "휴직", "연수", "교직원", "교육공무직", "기간제", "급여", "보험", "건강검진", "상담", "심리"),
    ),
    "pen_hr": BoardSource(
        code="pen_hr",
        label="부산광역시교육청 인사e-커뮤니티 자료실(복무)",
        base_url="https://www.pen.go.kr",
        list_path="/main/na/ntt/selectNttList.do",
        bbs_id="2492",
        mi="31049",
        org="부산광역시교육청",
        region="부산",
        default_category="복무·휴가",
        notes="지방공무원 학습휴가·장기재직휴가·유연근무·포상휴가 운영지침",
    ),
    "goegn_help": BoardSource(
        code="goegn_help",
        label="구리남양주교육지원청 교육공무직원도움방 자료실",
        base_url="https://goegn.kr",
        list_path="/goegn/na/ntt/selectNttList.do",
        bbs_id="8355",
        mi="13514",
        org="구리남양주교육지원청",
        region="경기",
        default_category="기간제·공무직",
        notes="교육공무직원 급여·복무·맞춤형복지 업무 매뉴얼",
    ),
}

# 17개 시·도교육청 + 전국 — `region` 값과 화면 필터가 같은 표기를 쓴다
EDU_REGIONS = (
    "전국", "서울", "경기", "인천", "부산", "대구", "광주", "대전", "울산", "세종",
    "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주",
)


def adapter(code: str, *, timeout: float = 30) -> EgovBoard:
    try:
        source = SOURCES[code]
    except KeyError as error:
        raise KeyError(f"모르는 소스입니다: {code} (가능: {', '.join(SOURCES)})") from error
    return EgovBoard(source, timeout=timeout)


def list_sources() -> list[BoardSource]:
    return list(SOURCES.values())


__all__ = ["SOURCES", "EDU_REGIONS", "adapter", "list_sources", "BoardSource", "EgovBoard"]
