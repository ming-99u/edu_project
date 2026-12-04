import type { Metadata } from "next";
import ChildcareTimeCalculator from "./ChildcareTimeCalculator";
import CalcRelatedPrograms from "@/components/CalcRelatedPrograms";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { calculatorJsonLd } from "@/lib/calc-seo";
import { listCalcRelatedPrograms } from "@/lib/db";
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
    images: [{ url: `${SITE_URL}/og-default.png`, width: 1200, height: 630 }],
    title: TITLE,
    description: DESCRIPTION,
    url: `${SITE_URL}/calculator/childcare-time`,
    siteName: SITE_NAME,
    locale: "ko_KR",
  },
};

// 계산은 브라우저에서만 한다 — 자녀 생년월일이 서버에 남지 않는다.
// 배포 때 만든 HTML 을 그대로 보낸다 — 시간 갱신(ISR) 없음(docs/isr-cache.md).
export const revalidate = false;

export default async function Page() {
  const today = kstToday();
  const related = await listCalcRelatedPrograms({ categories: ["복무·휴가", "맞춤형복지"], limit: 3 }).catch(() => []);
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(calculatorJsonLd("childcare", { url: SITE_URL, name: SITE_NAME })) }}
      />
      <ChildcareTimeCalculator today={today} />

      <div className="mx-auto max-w-2xl space-y-4 px-4 pb-12">
        <Card elevation="low" padding={5}>
          <Heading level={2} className="mb-1">육아시간 기준 (「지방공무원 복무규정」 제7조의7⑧)</Heading>
          <div className="mt-3 overflow-x-auto rounded-xl border border-[var(--border)]">
            <table className="w-full border-collapse text-left text-[13.5px]">
              <thead>
                <tr className="bg-[var(--surface-subtle)]">
                  <th scope="col" className="border-b border-[var(--border)] px-3 py-2 font-semibold">항목</th>
                  <th scope="col" className="border-b border-[var(--border)] px-3 py-2 font-semibold">기준</th>
                </tr>
              </thead>
              <tbody>
                {[
                  ["대상 자녀", "만 8세 이하 또는 초등학교 2학년 이하"],
                  ["사용 기간", "자녀 1명당 총 36개월 범위"],
                  ["1일 사용 시간", "최대 2시간"],
                  ["1일 근무시간이 4시간 이하인 날", "1시간"],
                  ["다른 제도와의 관계", "육아휴직·모성보호시간과 별개"],
                ].map(([item, basis]) => (
                  <tr key={item}>
                    <th scope="row" className="border-b border-[var(--border)] px-3 py-2 font-medium text-[var(--text)]">{item}</th>
                    <td className="border-b border-[var(--border)] px-3 py-2 text-[var(--text-muted)]">{basis}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-[12.5px] leading-relaxed text-[var(--text-subtle)]">
            계산기는 월 평균 근무일(기본 22일)과 1일 사용 시간을 곱해 남은 시간을 보여 줘요. 실제 사용 가능 시간은
            소속 기관 복무 담당자에게 확인하세요.
          </p>
        </Card>

        <CalcRelatedPrograms kind="childcare" initialOffice="" initialItems={related} />
      </div>
    </div>
  );
}
