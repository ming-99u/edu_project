import type { Metadata } from "next";
import LeaveCalculator from "./LeaveCalculator";
import CalcRelatedPrograms from "@/components/CalcRelatedPrograms";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { calculatorJsonLd } from "@/lib/calc-seo";
import { listCalcRelatedPrograms } from "@/lib/db";
import { SITE_NAME, SITE_URL } from "@/lib/site";
import { kstToday } from "@/lib/today";

const TITLE = "교직원 연가 일수 계산기 — 재직기간으로 2026년 연가·보상일 계산";
const DESCRIPTION =
  "임용일을 넣으면 「지방공무원 복무규정」 제7조 표로 올해 연가 일수와 남은 연가, 연가보상 가능 일수를 계산해요. 유사경력 가산·시간선택제 환산·연가보상 20일 상한까지 함께 확인하세요.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: `${SITE_URL}/calculator/leave` },
  openGraph: { images: [{ url: `${SITE_URL}/og-default.png`, width: 1200, height: 630 }], title: TITLE, description: DESCRIPTION, url: `${SITE_URL}/calculator/leave`, siteName: SITE_NAME, locale: "ko_KR" },
};

// 계산은 브라우저에서만 한다 — 이 페이지는 정적이고 입력값이 서버에 남지 않는다.
// 배포 때 만든 HTML 을 그대로 보낸다 — 시간 갱신(ISR) 없음(docs/isr-cache.md).
export const revalidate = false;

/** 재직기간별 연가 일수 — 「지방공무원 복무규정」 제7조 제1항 표 (lib/calc-leave.ts 와 같은 값) */
const LEAVE_TABLE = [
  ["1개월 이상 1년 미만", "11일"],
  ["1년 이상 3년 미만", "15일"],
  ["3년 이상 4년 미만", "16일"],
  ["4년 이상 5년 미만", "17일"],
  ["5년 이상 6년 미만", "20일"],
  ["6년 이상", "21일"],
];

export default async function Page() {
  // 임용일 → 재직기간의 기준일. 서버 렌더와 브라우저가 같은 값을 쓰도록 오늘 날짜를 서버가 넘긴다.
  const today = kstToday();
  const related = await listCalcRelatedPrograms({ categories: ["복무·휴가", "수당·급여"], limit: 3 }).catch(() => []);
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(calculatorJsonLd("leave", { url: SITE_URL, name: SITE_NAME })) }}
      />
      <LeaveCalculator today={today} />

      <div className="mx-auto max-w-2xl space-y-4 px-4 pb-12">
        {/* 정적 기준표 — 자바스크립트 없이도 읽히고, 외부 에이전트가 그대로 인용할 수 있다 */}
        <Card elevation="low" padding={5}>
          <Heading level={2} className="mb-1">재직기간별 연가 일수 (2024. 7. 2. 개정)</Heading>
          <p className="mb-3 text-[13.5px] leading-relaxed text-[var(--text-subtle)]">
            「지방공무원 복무규정」 제7조 제1항 표예요. 재직기간은 연월일수로 계산하고, 휴직·정직·직위해제 기간은
            원칙적으로 산입하지 않아요.
          </p>
          <div className="overflow-x-auto rounded-xl border border-[var(--border)]">
            <table className="w-full border-collapse text-left text-[13.5px]">
              <thead>
                <tr className="bg-[var(--surface-subtle)]">
                  <th scope="col" className="border-b border-[var(--border)] px-3 py-2 font-semibold">재직기간</th>
                  <th scope="col" className="border-b border-[var(--border)] px-3 py-2 font-semibold">연가 일수</th>
                </tr>
              </thead>
              <tbody>
                {LEAVE_TABLE.map(([period, days]) => (
                  <tr key={period}>
                    <th scope="row" className="border-b border-[var(--border)] px-3 py-2 font-medium text-[var(--text)]">{period}</th>
                    <td className="border-b border-[var(--border)] px-3 py-2 text-[var(--text-muted)]">{days}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul className="mt-3 list-disc space-y-1 pl-5 text-[13px] text-[var(--text-muted)]">
            <li>연가보상비를 지급할 수 있는 연가 일수는 20일을 초과할 수 없어요.</li>
            <li>경력직·특수경력직으로 재직 5년 미만이고 조례가 정한 유사경력이 있으면 각각 3일을 더해요.</li>
            <li>병가(제7조의5 제2항 병가는 제외)를 받지 않거나, 연가보상비를 받지 못한 잔여 연가가 있으면 다음 해에 1일을 더해요.</li>
            <li>교원은 「교원휴가에 관한 예규」를 따르므로 위 표는 참고값이에요.</li>
          </ul>
        </Card>

        <CalcRelatedPrograms kind="leave" initialOffice="" initialItems={related} />
      </div>
    </div>
  );
}
