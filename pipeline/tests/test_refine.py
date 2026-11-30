"""2차 가공 — 원문에 있는 값만 뽑는지."""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from edu_data import refine  # noqa: E402

TEXT = """[2026년 공무원 맞춤형복지제도 운영계획.hwpx]
2026년 공무원 맞춤형 복지제도 운영 계획
3. 적용기간: 2026. 1. 1.~12. 31.
❍ 자율항목 복지점수 청구 마감: 2026. 12. 15.
4. 적용 대상
❍ 충청북도교육감 소속 공무원
❍ 사립 중·고·특수학교 교직원(교원, 사무직원)
❍ 교육공무직원, 기간제교원은 별도 지침 적용
5. 적용 제외
❍ 주 평균 20시간 미만 근무자
가. 기본복지점수: 1,000점 일률 배정
나. 가족복지점수: 배우자 100점, 자녀 첫째 50점
제출서류: 신청서, 재직증명서, 가족관계증명서
❍ 복지점수는 당해 연도에만 사용할 수 있고 다음 연도로 이월되지 않습니다.
❍ 문의처: 충청북도교육청 노사정책부 043-290-2203
"""


class BuildGuideTest(unittest.TestCase):
    def setUp(self):
        self.program = {
            "name": "2026년 공무원 맞춤형복지제도 운영계획",
            "provider": "충청북도교육청",
            "url": "https://cutis.cbe.go.kr/dept-23/na/ntt/selectNttInfo.do?nttSn=1569968&mi=11230",
            "attachment_text": TEXT,
            "attachments": [
                {"name": "2026년 공무원 맞춤형복지제도 운영계획.hwpx", "url": "https://cutis.cbe.go.kr/upload/a.hwpx"},
                {"name": "첨부파일없음.hwp", "url": "https://cutis.cbe.go.kr/upload/none.hwp"},
                {"name": "사진.jpg", "url": "https://cutis.cbe.go.kr/upload/photo.jpg"},
            ],
        }
        self.guide = refine.build_guide(self.program)

    def test_quick(self):
        quick = self.guide["quick"]
        self.assertEqual(quick["who"], "충청북도교육감 소속 공무원")
        self.assertIn("1,000점", quick["amount"])
        self.assertEqual(quick["when"], "적용기간: 2026. 1. 1.~12. 31.")
        self.assertEqual(quick["where"], "충청북도교육청 홈페이지")

    def test_checklist_stops_at_next_section(self):
        checklist = self.guide["checklist"]
        self.assertIn("충청북도교육감 소속 공무원", checklist)
        self.assertIn("사립 중·고·특수학교 교직원(교원, 사무직원)", checklist)
        self.assertNotIn("적용 제외", checklist)
        self.assertFalse(any("20시간 미만" in c for c in checklist), checklist)

    def test_documents_and_forms(self):
        self.assertIn("신청서", " ".join(self.guide["documents"]))
        names = [f["name"] for f in self.guide["forms"]]
        self.assertEqual(names, ["2026년 공무원 맞춤형복지제도 운영계획.hwpx"], "자리표시·이미지는 빼고 문서만")

    def test_mistakes_and_contact(self):
        self.assertTrue(any("이월" in m or "마감" in m for m in self.guide["mistakes"]))
        self.assertIn("043-290-2203", self.guide["contact"])
        self.assertTrue(any("문의" in f["q"] for f in self.guide["faq"]))

    def test_sources_point_to_original(self):
        self.assertEqual(self.guide["sources"][0]["url"], self.program["url"])

    def test_no_attachment_keeps_guide_without_forms(self):
        guide = refine.build_guide({"name": "안내", "attachment_text": ""})
        self.assertNotIn("forms", guide)
        self.assertNotIn("quick", guide)
        self.assertEqual(guide["headline"], "안내")

    def test_columns_from_guide(self):
        columns = refine.columns_from_guide(self.guide)
        self.assertEqual(columns["target"], "충청북도교육감 소속 공무원")
        self.assertIn("1,000점", columns["amount"])
        self.assertTrue(columns["documents"])
        self.assertEqual(columns["guide"]["version"], refine.GUIDE_VERSION)


if __name__ == "__main__":
    unittest.main()
