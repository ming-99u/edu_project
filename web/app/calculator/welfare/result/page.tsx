/**
 * 조건이 담긴 맞춤형복지 계산기 주소의 **서버 계산 결과** 화면.
 *
 * 왜 있나 (2026-12-12 점검)
 *  `/calculator/welfare` 는 배포 때 만든 정적 HTML 이라 어떤 조건으로 열어도 화면 HTML 에는
 *  기본값(서울·근속 0년 = 1,300점)이 적혀 있었다. 브라우저에서는 하이드레이션 뒤에 조건이 채워지지만,
 *  자바스크립트를 실행하지 않는 AI·검색 크롤러는 그 기본값을 그 조건의 답으로 인용했다.
 *  그래서 middleware.ts 가 **계산기 파라미터가 붙은 요청만** 이 화면으로 넘기고,
 *  이 화면은 서버에서(lib/calc-result.ts → lib/calc-welfare.ts, 화면 계산기와 같은 함수로) 계산해
 *  조건·결과·계산 내역을 HTML 로 그린다.
 *
 *  - 파라미터가 없는 요청은 지금처럼 정적 계산기 화면이 그대로 답한다(Workers CPU 절약, docs/isr-cache.md).
 *  - 계산기 자체는 브라우저에서 붙인다(components/CalcMountOnly) — 서버 HTML 은 요약만 담아 가볍게 둔다.
 *  - 개인정보: 주소로 넘어오는 값(교육청·근속연수·가족 수)은 비밀이 아니며, 계산은 서버에 저장하지 않는다.
 */
import type { Metadata } from "next";
import { cache } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import Link from "next/link";
import WelfareCalculator from "../WelfareCalculator";
import CalcMountOnly from "@/components/CalcMountOnly";
import { loadWelfareOffices } from "@/lib/calc-rules";
import { listCalcRelatedPrograms } from "@/lib/db";
import { parseWelfareParams, type ParamSource } from "@/lib/calc-params";
import { welfareResultView, type CalcRow } from "@/lib/calc-result";
import type { WelfareInput, WelfareOffice } from "@/lib/calc-welfare";
import { SITE_NAME, SITE_URL } from "@/lib/site";

// 조건이 붙은 요청만 오므로 요청마다 계산한다 — 정적 페이지(계산기 본화면)는 그대로 둔다.
export const dynamic = "force-dynamic";

type RawSearch = { [key: string]: string | string[] | undefined };

/** 주소 파라미터 → 화면 계산기와 같은 기본값의 입력 */
function welfareInput(source: ParamSource, offices: WelfareOffice[]): WelfareInput {
  const prefill = parseWelfareParams(source, offices.map((office) => office.code));
  return {
    office: prefill.office ?? offices[0]?.code ?? "서울",
    serviceYears: prefill.years ?? 0,
    spouse: prefill.spouse ?? false,
    dependents: prefill.dependents ?? 0,
    children: prefill.children ?? 0,
    hireMonth: prefill.hireMonth ?? null,
    fixedTerm: prefill.fixedTerm ?? false,
    contractMonths: prefill.contractMonths,
    healthCheckup: prefill.healthCheckup ?? false,
    insuranceOptOutPoints: prefill.optOut ?? 0,
  };
}

function searchOf(raw: RawSearch): ParamSource {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(raw)) {
    if (typeof value === "string") params.set(key, value);
  }
  return params;
}

// generateMetadata 와 본문이 같은 요청에서 두 번 부른다 — cache 로 한 번만 계산한다
const compute = cache(async (raw: RawSearch) => {
  const offices = await loadWelfareOffices();
  const input = welfareInput(searchOf(raw), offices);
  const view = welfareResultView(input, offices);
  const related = await listCalcRelatedPrograms({ office: input.office, categories: ["맞춤형복지"], limit: 3 }).catch(
    () => [],
  );
  return { offices, input, view, related };
});

export async function generateMetadata({ searchParams }: { searchParams: Promise<RawSearch> }): Promise<Metadata> {
  const { view } = await compute(await searchParams);
  return {
    title: "맞춤형복지 점수 계산 결과 — 입력한 조건 기준",
    description: view.headline,
    // 계산기 본화면이 대표 주소다 — 조건별 결과 화면이 색인 대표가 되지 않게
    alternates: { canonical: `${SITE_URL}/calculator/welfare` },
  };
}

function RowTable({ rows, caption }: { rows: CalcRow[]; caption: string }) {
  return (
    <div className="mt-3 overflow-x-auto rounded-xl border border-[var(--border)]">
      <table className="w-full border-collapse text-left text-[13.5px]">
        <caption className="sr-only">{caption}</caption>
        <tbody>
          {rows.map((row) => (
            <tr key={row.label}>
              <th scope="row" className="border-b border-[var(--border)] px-3 py-2 font-medium text-[var(--text)]">
                {row.label}
              </th>
              <td className="border-b border-[var(--border)] px-3 py-2 text-[var(--text-muted)]">{row.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default async function WelfareResultPage({ searchParams }: { searchParams: Promise<RawSearch> }) {
  const { offices, input, view, related } = await compute(await searchParams);
  const office = offices.find((item) => item.code === input.office) ?? offices[0];
  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "WebPage",
    "@id": `${SITE_URL}/calculator/welfare#result`,
    name: `맞춤형복지 점수 계산 결과 (${office?.office ?? input.office})`,
    description: `${view.headline} ${view.note}`.slice(0, 500),
    url: `${SITE_URL}/calculator/welfare`,
    inLanguage: "ko-KR",
  };

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }} />

      <div className="mx-auto max-w-2xl px-4 py-10">
        <div className="mb-6">
          <Link href="/calculator" className="text-sm text-[var(--text-subtle)] underline underline-offset-2">
            ← 계산기 목록
          </Link>
        </div>

        <Card elevation="low" padding={5}>
          <div className="flex flex-wrap items-center gap-2">
            <Heading level={1}>맞춤형복지 점수 계산 결과</Heading>
            <Badge variant="info" label={office?.verified ? "지침 원문 확인" : "국가 기준 참고값"} />
          </div>
          <Text as="p" display="block" className="mt-3 text-[16px] font-semibold leading-relaxed text-[var(--text)]">
            {view.headline}
          </Text>
          <Text as="p" display="block" size="sm" color="secondary" className="mt-2 leading-relaxed">
            아래 조건으로 계산했어요. 조건을 바꾸려면 계산기에서 교육청·근속연수·가족 수를 고치면 됩니다.
          </Text>

          <Text as="h2" display="block" weight="semibold" className="mt-5">
            입력한 조건
          </Text>
          <RowTable rows={view.conditions} caption="입력한 조건" />

          <Text as="h2" display="block" weight="semibold" className="mt-5">
            계산 내역 (1점 = 1,000원)
          </Text>
          <RowTable rows={view.breakdown} caption="점수 계산 내역" />

          <Text as="p" display="block" size="sm" color="secondary" className="mt-4 leading-relaxed">
            {view.note}
          </Text>
        </Card>

        {/* 계산기는 브라우저에서 붙인다 — 서버 HTML 은 위 요약만 담아 Workers CPU 를 아낀다 */}
        <CalcMountOnly>
          <WelfareCalculator offices={offices} initialRelated={related} />
        </CalcMountOnly>

        <div className="mt-6 text-[13px] leading-relaxed text-[var(--text-subtle)]">
          <p>
            {SITE_NAME}의 계산기는 교육청 지침 원문에서 확인한 배정 기준(서울·경기·충북·제주)과 인사혁신처 국가
            기준을 함께 씁니다. 확인하지 못한 교육청은 참고값이라고 밝힙니다.{" "}
            <Link href="/calculator/welfare" className="underline underline-offset-2">
              기준표와 계산기 안내 보기
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
