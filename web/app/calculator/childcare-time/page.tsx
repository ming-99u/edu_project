import type { Metadata } from "next";
import ChildcareTimeCalculator from "./ChildcareTimeCalculator";
import { SITE_NAME, SITE_URL } from "@/lib/site";
import { kstToday } from "@/lib/today";

const TITLE = "육아시간 계산기 — 만 8세 이하 36개월·1일 2시간 남은 시간";
const DESCRIPTION =
  "자녀 생년월일과 사용한 개월을 넣으면 「지방공무원 복무규정」 제7조의7⑧ 기준으로 남은 육아시간(36개월 범위, 1일 최대 2시간)을 계산해요. 시간선택제(하루 4시간 이하)는 1일 1시간으로 계산합니다.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: `${SITE_URL}/calculator/childcare-time` },
  openGraph: {
    title: TITLE,
    description: DESCRIPTION,
    url: `${SITE_URL}/calculator/childcare-time`,
    siteName: SITE_NAME,
    locale: "ko_KR",
  },
};

// 계산은 브라우저에서만 한다 — 자녀 생년월일이 서버에 남지 않는다.
export const revalidate = 300;

export default function Page() {
  const today = kstToday();
  return <ChildcareTimeCalculator today={today} />;
}
