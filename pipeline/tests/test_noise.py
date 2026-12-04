"""행사·보도자료 제목 거르기 (2026-12-04)."""

import unittest

from edu_data import noise


class NoiseTest(unittest.TestCase):
    def test_press_release_titles_are_noise(self):
        self.assertTrue(noise.is_noise("함현고등학교, 나도 작가반 출판 기념회 개최"))
        self.assertTrue(noise.is_noise("수원교육지원청, 초등보육전담사 민원친절교육 성료"))
        self.assertTrue(noise.is_noise("2026 청소년 합창 축제 성료"))

    def test_real_work_documents_pass(self):
        self.assertFalse(noise.is_noise("2026년 교육공무직원 맞춤형복지 업무처리 지침"))
        self.assertFalse(noise.is_noise("부산광역시교육감 소속 지방공무원 학습휴가 운영지침(2026 개정)"))
        self.assertFalse(noise.is_noise("2026년 단체협약 해설 및 이행계획"))
        self.assertFalse(noise.is_noise(""))


if __name__ == "__main__":
    unittest.main()
