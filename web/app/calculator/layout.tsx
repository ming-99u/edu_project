import type { Metadata } from "next";

// 계산기 구역 공통 제목 틀 — 하위 페이지 제목에 사이트 이름을 붙인다.
// (루트 layout 의 template 을 그대로 쓰면 하위 title 이 문자열일 때도 붙지만,
//  계산기만 "계산기" 라는 단어가 두 번 들어가지 않게 여기서 한 번 정리한다)
export const metadata: Metadata = {
  title: { default: "교직원 계산기", template: "%s | 교원모아" },
};

export default function CalculatorLayout({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}
