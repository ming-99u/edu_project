import type { Metadata } from "next";
import LeaveCalculator from "./LeaveCalculator";
import { SITE_NAME, SITE_URL } from "@/lib/site";
import { kstToday } from "@/lib/today";

const TITLE = "교직원 연가 일수 계산기 — 재직기간으로 2026년 연가·보상일 계산";
const DESCRIPTION =
  "임용일을 넣으면 「지방공무원 복무규정」 제7조 표로 올해 연가 일수와 남은 연가, 연가보상 가능 일수를 계산해요. 유사경력 가산·시간선택제 환산·연가보상 20일 상한까지 함께 확인하세요.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: `${SITE_URL}/calculator/leave` },
  openGraph: { title: TITLE, description: DESCRIPTION, url: `${SITE_URL}/calculator/leave`, siteName: SITE_NAME, locale: "ko_KR" },
};

// 계산은 브라우저에서만 한다 — 이 페이지는 정적(ISR)이고 입력값이 서버에 남지 않는다.
export const revalidate = 300;

export default function Page() {
  // 임용일 → 재직기간의 기준일. 서버 렌더와 브라우저가 같은 값을 쓰도록 오늘 날짜를 서버가 넘긴다.
  const today = kstToday();
  return <LeaveCalculator today={today} />;
}
