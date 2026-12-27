"""수집 소스 목록 — 실제로 200 OK 와 첨부 추출까지 확인한 게시판만 등록한다.

교육청 게시판은 CMS 가 세 가지다. 어댑터는 셋이고, 새 게시판은 그 CMS 에 맞는 항목 한 줄만 더하면 된다.

  * 전자정부 표준프레임워크 `selectNttList.do`     → egov_board.EgovBoard
  * 오픈워크스 `BD_selectBbsList.do`              → openworks.OpenworksBoard (경남·서울 부서 홈페이지)
  * 전북 자체 CMS `/board/list.jbe`                → jbe.JbeBoard (전북교육청)

확인일: 2026-11-30 (전자정부 7곳) · 2026-12-02 (경남·서울·전북 추가)

여기서 항목을 지우는 것이 곧 **소스 은퇴**다. 이미 공개된 그 소스의 글은 다음 반영
(`apply-refined`) 때 `status='retired'` 로 내려가 목록·검색·상세에서 빠진다
(`pipeline.retire_orphan_sources`, 2026-12-05). 게시판이 잠깐 죽었을 때는 항목을 지우지 말고
그대로 두세요 — 수집만 실패하고 기존 글은 남습니다. 지우면 그 글이 다음 날 내려갑니다.
"""

from __future__ import annotations

from typing import Any, Protocol

from .egov_board import BoardSource, EgovBoard
from .jbe import JbeBoard, JbeSource
from .jje import JjeBoard, JjeSource
from .openworks import OpenworksBoard, OpenworksSource


class BoardAdapter(Protocol):
    """어댑터가 공통으로 갖는 메서드 — CLI·verify_sources 가 이 이름만 쓴다."""

    source: Any

    def entries(self, page: int = 1) -> list[Any]: ...

    def detail(self, ntt_sn: str) -> Any: ...

    def to_program(self, entry: Any, detail: Any | None = None) -> Any: ...

    def collect(self, **kwargs: Any) -> list[Any]: ...


SOURCES: dict[str, Any] = {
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
    # ── 2026-12-04: goe_press(경기도교육청 보도자료)는 뺐다 ──────────
    # 게시판 최신 10건이 "○○고, 나도 작가반 출판 기념회"·"△△축제 성료" 같은 행사 소식이었다.
    # 제목 필터(복지·복무…)를 걸어도 '축제·수상'이 섞여 들어와, 교직원 복지·복무 자료 사이에
    # 학교 행사 기사가 공개됐다. 경기 지역은 gew_welfare(교직원복지센터)가 계속 맡는다.
    # (다른 게시판에 섞여 올라오는 행사 글은 src/edu_data/noise.py 가 제목으로 거른다)
    # ── 인천 (2026-12-04 라이브 확인: 목록 10건·상세·첨부 hwpx) ─────
    "ice_labor": BoardSource(
        code="ice_labor",
        label="인천광역시교육청 노사협력과 자료실",
        # 2026-12-24: `https://ice.go.kr`는 302→www.ice.go.kr 한 홉을 더 거친다.
        # 해외 러너에서 이 리다이렉트 구간에 메타 리프레시(77B → www.ice.go.kr/law/main.do)가 나와 차단됐다(12-20·12-24).
        # www 호스트를 직접 부른다(이 작업환경 200·197KB 확인).
        base_url="https://www.ice.go.kr",
        list_path="/ice/na/ntt/selectNttList.do",
        bbs_id="2084",
        mi="12306",
        org="인천광역시교육청",
        region="인천",
        default_category="기간제·공무직",
        notes="교육공무직원 보수·복무·특별휴가, 인사노무관리 연수 자료, 교섭·협의 합의서",
        title_keywords=("복무", "보수", "급여", "휴가", "휴직", "노무", "인사", "복지", "단체협약", "교섭", "건강검진", "연수"),
        # 2026-12-20: 해외 러너에서 77바이트 메타 리프레시만 받고 0건 '성공'으로 넘어갔다.
        # 브라우저 헤더를 보강하고, 한 번에 5건 미만이면 차단·0건으로 올려 source_status='blocked' 로 남긴다.
        use_browser_headers=True,
        min_expected=5,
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
    # ── 오픈워크스 CMS (2026-12-02 라이브 확인) ──────────────────
    "gne_biz": OpenworksSource(
        code="gne_biz",
        label="경상남도교육청 노사협력과 자료실",
        base_url="https://www.gne.go.kr",
        bbs_sn="1464",
        org="경상남도교육청",
        region="경남",
        default_category="맞춤형복지",
        list_path="/user/bbs/BD_selectBbsList.do",
        # 노사협력과 자료실 메뉴 코드 — 이 값을 빼면 같은 게시판 번호라도 사이트 기본 게시판
        # (전 부서 공지)이 나와, 최신 10건이 모두 다른 부서 글이라 복지 지침이 0건이 됐다(2026-12-02).
        list_params=(("q_clsfNo", "1"), ("q_lwrkCdId", "15"), ("q_rowPerPage", "10")),
        notes="맞춤형복지 업무 처리기준(공무원·교육공무직원·기간제교원), 단체보험 사전선택, 교육공무직 인사·노무 자료",
        title_keywords=("복지", "복무", "수당", "휴가", "휴직", "급여", "보험", "연수", "교직원", "교육공무직", "기간제", "건강검진", "연가", "육아", "전보", "퇴직", "노무", "단체협약", "취업규칙", "인력관리"),
    ),
    "sen_welfare": OpenworksSource(
        code="sen_welfare",
        label="서울특별시교육청 노사협력담당관 맞춤형 복지제도 운영",
        base_url="https://buseo.sen.go.kr",
        bbs_sn="1233",
        org="서울특별시교육청",
        region="서울",
        default_category="맞춤형복지",
        list_path="/buseo/bu08/user/bbs/BD_selectBbsList.do",
        notes="공무원·기간제교원·교육공무직원 맞춤형복지 업무처리 지침, 단체보험 청구",
    ),
    # ── 제주 CMS (2026-12-04 라이브 확인) ──────────────────────
    "jje_hr": JjeSource(
        code="jje_hr",
        label="제주특별자치도교육청 총무과 자료실",
        base_url="https://www.jje.go.kr",
        board_id="BBS_0000077",
        menu_cd="DOM_000000115014002000",
        org="제주특별자치도교육청",
        region="제주",
        default_category="복무·휴가",
        min_per_run=4,
        notes="지방공무원 유연근무제·포상휴가·장기재직휴가·시간외근무 연가전환 운영지침, 맞춤형복지 운영계획",
        # 게시판에 인사·포상·차량 자료도 섞여 있다 — 교직원 복지·복무와 관계된 제목만 담는다
        title_keywords=(
            "복무", "휴가", "휴직", "연가", "당직", "근무", "초과근무", "육아", "출산",
            "맞춤형복지", "맞춤형 복지", "단체보험", "보험", "건강검진",
        ),
    ),
    # ── 2026-12-27: jbe_budget(전북특별자치도교육청 재무과 부서자료실)은 은퇴했다 ──
    # 12월 내내 21일 연속 실패(RemoteDisconnected, 성공 기록 없음)였다. www.jbe.go.kr 은
    # TLS 핸드셰이크 뒤 요청을 보내면 응답 없이 연결을 끊는다 — 브라우저 헤더·재시도·타임아웃
    # 단축·HTTP/1.0·HTTP/2·TLS1.2 어느 방법으로도 안 풀렸다(해외·클라우드 IP 차단으로 보임).
    # 매일 아침 수집이 이 한 곳에서 1분 가까이 붙들리고, /llms.txt·/admin·/api/stats 상태 줄에
    # "연속 21일 실패"가 계속 남았다. 전북 자료는 관리자가 브라우저로 직접 본다.
    # 전북 재무과에서 들어온 공개 글은 1건뿐(jbe_budget:1140057)이라, 사용자 결정(2026-12-27
    # "기존 건만 유지하고 나머지는 은퇴")에 따라 그 1건은 pipeline.RETIRE_PRESERVE_IDS 로 보존한다
    # — retire_orphan_sources 가 내리지 않는다(보존 목록 밖의 은퇴 소스 글은 지금처럼 내린다).
    # 전북 CMS 어댑터(sources/jbe.py)는 다른 전북 게시판이 열리면 쓰려고 남긴다.
    # ── 공고형: 실제 접수 마감일이 있는 게시판 (2026-12-06) ──────────
    # 기존 10곳은 모두 '자료실(지침)'이라 /open(7일 내 마감)에 뜨는 글이 없었다.
    # 아래 두 곳은 학교·교육공무직 채용 공고로, 본문에 접수기간이 적혀 마감일이 만들어진다.
    "pen_job": BoardSource(
        code="pen_job",
        label="부산광역시교육청 학교인력채용",
        base_url="https://www.pen.go.kr",
        list_path="/main/na/ntt/selectNttList.do",
        bbs_id="2364",
        mi="30367",
        org="부산광역시교육청",
        region="부산",
        default_category="기간제·공무직",
        notes="시간강사·배움터지킴이·조리사 등 학교 채용 공고 — 본문 '접수기간/원서접수' 에서 마감일",
    ),
    "gne_job": OpenworksSource(
        code="gne_job",
        label="경상남도교육청 교육공무직원 채용시험",
        base_url="https://www.gne.go.kr",
        bbs_sn="1254",
        org="경상남도교육청",
        region="경남",
        default_category="기간제·공무직",
        list_path="/user/bbs/BD_selectBbsList.do",
        # 부서 필터(q_clsfNo·q_lwrkCdId)를 걸면 다른 부서 게시판이라 0건이 된다 — 이 게시판은 파라미터 없이 연다
        list_params=(),
        notes="교육공무직원 채용시험 시행계획·응시원서 접수 안내",
    ),
}

# 17개 시·도교육청 + 전국 — `region` 값과 화면 필터가 같은 표기를 쓴다
EDU_REGIONS = (
    "전국", "서울", "경기", "인천", "부산", "대구", "광주", "대전", "울산", "세종",
    "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주",
)


def adapter(code: str, *, timeout: float = 30) -> BoardAdapter:
    """소스 코드 → 어댑터. CMS 가 다른 소스는 각자의 클래스로 돌려준다."""
    try:
        source = SOURCES[code]
    except KeyError as error:
        raise KeyError(f"모르는 소스입니다: {code} (가능: {', '.join(SOURCES)})") from error
    if isinstance(source, OpenworksSource):
        return OpenworksBoard(source, timeout=timeout)
    if isinstance(source, JbeSource):
        return JbeBoard(source, timeout=timeout)
    if isinstance(source, JjeSource):
        return JjeBoard(source, timeout=timeout)
    return EgovBoard(source, timeout=timeout)


def list_url_of(source: Any) -> str:
    """화면·로그에 보여 줄 목록 주소 — CMS 마다 파라미터 이름이 달라 여기서 하나로 만든다."""
    if isinstance(source, OpenworksSource):
        return f"{source.base_url}{source.list_path}?q_bbsSn={source.bbs_sn}"
    if isinstance(source, JbeSource):
        return f"{source.base_url}{source.list_path}?boardId={source.board_id}&menuCd={source.menu_cd}"
    if isinstance(source, JjeSource):
        return f"{source.base_url}{source.list_path}?boardId={source.board_id}&menuCd={source.menu_cd}"
    return f"{source.base_url}{source.list_path}?bbsId={source.bbs_id}&mi={source.mi}"


def list_sources() -> list[BoardSource]:
    return list(SOURCES.values())


def active_codes() -> tuple[str, ...]:
    """지금 수집 중인 소스 코드 — 은퇴 소스 판별의 유일한 기준(오늘 수집 건수가 아니다)."""
    return tuple(SOURCES)


__all__ = [
    "SOURCES",
    "EDU_REGIONS",
    "active_codes",
    "adapter",
    "list_sources",
    "list_url_of",
    "BoardSource",
    "EgovBoard",
    "OpenworksSource",
    "JbeSource",
    "JjeSource",
]
