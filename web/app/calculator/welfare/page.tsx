import type { Metadata } from "next";
import WelfareCalculator from "./WelfareCalculator";
import WelfareScoreTable from "@/components/WelfareScoreTable";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { loadWelfareOffices } from "@/lib/calc-rules";
import { calculatorJsonLd } from "@/lib/calc-seo";
import { listCalcRelatedPrograms } from "@/lib/db";
import { SITE_NAME, SITE_URL } from "@/lib/site";

const TITLE = "교직원 맞춤형복지 점수 계산기 — 교육청 배정 기준으로 내 복지점수 계산";
const DESCRIPTION =
  "교육청을 고르고 근속연수·부양가족·발령 시기를 넣으면 올해 맞춤형복지 점수(1점=1,000원)를 계산해요. 서울·경기 지침 기준과 국가 기준 참고값, 3월 발령 월할 계산, 단체보험 면제 점수까지 한 번에 확인하세요.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: `${SITE_URL}/calculator/welfare` },
  openGraph: { images: [{ url: `${SITE_URL}/og-default.png`, width: 1200, height: 630 }], title: TITLE, description: DESCRIPTION, url: `${SITE_URL}/calculator/welfare`, siteName: SITE_NAME, locale: "ko_KR" },
};

// 계산은 브라우저에서만 한다 — 이 페이지는 정적이고 입력값이 서버에 남지 않는다.
// 교육청 배정 기준은 매일 수집 파이프라인이 지침에서 뽑아 DB(edu_calc_rules)에 넣는다(lib/calc-rules.ts).
// 배포 때 만든 HTML 을 그대로 보낸다 — 시간 갱신(ISR) 없음(docs/isr-cache.md).
export const revalidate = false;

export default async function Page() {
  const offices = await loadWelfareOffices();
  // 계산기 아래 "내 교육청 자료"의 첫 목록 — 기본 교육청(서울) 기준. 교육청을 바꾸면 브라우저가
  // /api/calc/related 로 그 교육청 자료를 받아 바꾼다(계산기 화면은 ISR 그대로).
  const initialRelated = await listCalcRelatedPrograms({ office: "서울", categories: ["맞춤형복지"], limit: 3 }).catch(() => []);
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(calculatorJsonLd("welfare", { url: SITE_URL, name: SITE_NAME })) }}
      />
      <WelfareCalculator offices={offices} initialRelated={initialRelated} />
      {/* 정적 기준표 — 외부 에이전트(ClaudeBot·GPTBot)와 첫 방문자가 자바스크립트 없이도 읽는 표.
          계산기 결과와 같은 자료(lib/calc-welfare.ts + DB 004)를 쓴다. */}
      <div className="mx-auto max-w-2xl px-4 pb-12">
        <Card elevation="low" padding={5}>
          <Heading level={2} className="mb-1">교육청별 배정 점수표 (2026)</Heading>
          <p className="mb-3 text-[13.5px] leading-relaxed text-[var(--text-subtle)]">
            지침 원문에서 확인한 서울·경기와 국가 기준을 나란히 놓았어요. 나머지 교육청은 참고값이며,
            정확한 배정 점수는 맞춤형복지포털에서 확인하세요.
          </p>
          <WelfareScoreTable offices={offices} />
        </Card>
      </div>
    </div>
  );
}
