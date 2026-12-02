import type { Metadata } from "next";
import WelfareCalculator from "./WelfareCalculator";
import { loadWelfareOffices } from "@/lib/calc-rules";
import { SITE_NAME, SITE_URL } from "@/lib/site";

const TITLE = "교직원 맞춤형복지 점수 계산기 — 교육청 배정 기준으로 내 복지점수 계산";
const DESCRIPTION =
  "교육청을 고르고 근속연수·부양가족·발령 시기를 넣으면 올해 맞춤형복지 점수(1점=1,000원)를 계산해요. 서울·경기 지침 기준과 국가 기준 참고값, 3월 발령 월할 계산, 단체보험 면제 점수까지 한 번에 확인하세요.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: `${SITE_URL}/calculator/welfare` },
  openGraph: { title: TITLE, description: DESCRIPTION, url: `${SITE_URL}/calculator/welfare`, siteName: SITE_NAME, locale: "ko_KR" },
};

// 계산은 브라우저에서만 한다 — 이 페이지는 정적(ISR)이고 입력값이 서버에 남지 않는다.
// 교육청 배정 기준은 매일 수집 파이프라인이 지침에서 뽑아 DB(edu_calc_rules)에 넣는다(lib/calc-rules.ts).
export const revalidate = 300;

export default async function Page() {
  const offices = await loadWelfareOffices();
  return <WelfareCalculator offices={offices} />;
}
