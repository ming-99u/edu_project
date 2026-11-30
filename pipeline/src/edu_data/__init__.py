"""교원모아 수집 파이프라인 — biz_project·gov_project와 같은 인터페이스의 첨부 파서를 쓴다.

공개 진입점:

* ``edu_data.sources.egov_board`` — 전자정부 표준프레임워크 게시판(``selectNttList.do`` /
  ``selectNttInfo.do``) 공통 어댑터
* ``edu_data.attachments`` — HWP v5 / HWPX / HWPML / PDF 텍스트 추출 (두 저장소와 같은 파일)
* ``edu_data.refine`` — 규칙 기반 2차 가공(요약·대상·기간·서류·문의·서식)
"""

__version__ = "0.1.0"
