/**
 * 계산기 허브 (/calculator).
 *
 * 교직원 전용 계산기만 둔다.
 *  - 연가 일수  : 「지방공무원 복무규정」 제7조 표 (전국 공통 법령)
 *  - 육아시간   : 같은 규정 제7조의7⑧ (전국 공통 법령)
 *  - 맞춤형복지 점수 : 교육청 지침의 배정 기준 — 원문을 확인한 교육청(서울·경기)은 그 값으로,
 *    나머지는 국가 기준 참고값으로 계산하고 화면에 "참고값"이라고 적는다(lib/calc-welfare.ts).
 */
import { Breadcrumbs, BreadcrumbItem } from "@astryxdesign/core/Breadcrumbs";
import { Badge } from "@astryxdesign/core/Badge";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import type { Metadata } from "next";
import Link from "next/link";
import { SITE_NAME, SITE_URL } from "@/lib/site";

const TITLE = "교직원 계산기 — 연가 일수·육아시간·맞춤형복지 점수";
const DESCRIPTION =
  "교직원이 자주 찾는 계산 세 가지를 근거와 함께 제공해요. 재직기간으로 연가 일수, 자녀 나이로 남은 육아시간, 교육청 배정 기준으로 올해 맞춤형복지 점수를 계산합니다.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: `${SITE_URL}/calculator` },
  openGraph: { images: [{ url: `${SITE_URL}/og-default.png`, width: 1200, height: 630 }], title: TITLE, description: DESCRIPTION, url: `${SITE_URL}/calculator`, siteName: SITE_NAME, locale: "ko_KR" },
};

const CALCULATORS = [
  {
    href: "/calculator/leave",
    title: "연가 일수 계산기",
    desc: "임용일을 넣으면 올해 연가 일수, 남은 연가, 연가보상 가능 일수를 계산해요.",
    basis: "「지방공무원 복무규정」 제7조",
    tag: "2024.7.2. 개정 반영",
  },
  {
    href: "/calculator/childcare-time",
    title: "육아시간 계산기",
    desc: "만 8세 이하 자녀의 남은 육아시간을 36개월 범위에서 계산해요.",
    basis: "같은 규정 제7조의7⑧",
    tag: "1일 최대 2시간",
  },
  {
    href: "/calculator/welfare",
    title: "맞춤형복지 점수 계산기",
    desc: "교육청·근속연수·부양가족·발령 시기로 올해 복지점수(1점=1,000원)를 계산해요.",
    basis: "교육청 맞춤형복지 업무처리 지침 (서울·경기 확인)",
    tag: "17개 교육청 기준값",
  },
];

const UPCOMING = [
  { title: "호봉 승급일·정근수당", desc: "승급일(매월 1일)과 지급월(1·7월)만 먼저 정리할 예정이에요." },
];

export default function CalculatorPage() {
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <div className="mx-auto max-w-3xl px-4 py-10">
        <Breadcrumbs label="경로" separator="›" variant="supporting">
          <BreadcrumbItem href="/">홈</BreadcrumbItem>
          <BreadcrumbItem isCurrent>계산기</BreadcrumbItem>
        </Breadcrumbs>

        <header className="mb-8 mt-4">
          <Heading level={1}>교직원 계산기</Heading>
          <Text as="p" display="block" color="secondary" className="mt-2 max-w-2xl text-[15px] leading-[1.75]">{DESCRIPTION}</Text>
        </header>

        <VStack gap={3}>
          {CALCULATORS.map((c) => (
            <Link key={c.href} href={c.href} className="block">
              <Card elevation="low" padding={5} className="card-hover">
                <div className="flex flex-wrap items-center gap-2">
                  <Heading level={2}>{c.title}</Heading>
                  <Badge variant="info" label={c.tag} />
                </div>
                <Text as="p" display="block" color="secondary" className="mt-2">{c.desc}</Text>
                <Text as="p" display="block" size="sm" color="secondary" className="mt-2">근거 · {c.basis}</Text>
              </Card>
            </Link>
          ))}
        </VStack>

        <Card variant="muted" padding={5} className="mt-8">
          <VStack gap={2}>
            <Heading level={2}>숫자를 비교해 보기</Heading>
            <Text as="p" display="block" color="secondary" className="text-sm">
              교육청별 배정 점수, 정규·기간제교원 차이, 연가와 병가 기준을 표로 비교한 페이지가 있어요.
            </Text>
            <Link href="/compare" className="text-sm font-semibold text-[var(--accent-dark)] underline underline-offset-2">
              복지·복무 비교 페이지 보기 →
            </Link>
          </VStack>
        </Card>

        <section className="mt-10" aria-labelledby="upcoming">
          <Heading level={2} id="upcoming" className="mb-3">준비 중인 계산기</Heading>
          <VStack gap={2}>
            {UPCOMING.map((u) => (
              <Card key={u.title} variant="muted" padding={4}>
                <div className="flex flex-wrap items-center gap-2">
                  <Text size="sm" weight="semibold">{u.title}</Text>
                  <Badge variant="neutral" label="준비 중" />
                </div>
                <Text as="p" display="block" size="sm" color="secondary" className="mt-1">{u.desc}</Text>
              </Card>
            ))}
          </VStack>
        </section>

        <Card variant="muted" padding={5} className="mt-8">
          <VStack gap={2}>
            <Heading level={2}>계산 결과를 쓰기 전에</Heading>
            <ul className="list-disc space-y-1 pl-5 text-sm text-[var(--text-muted)]">
              <li>모든 계산은 <strong>브라우저에서만</strong> 하고 입력값을 서버에 저장하지 않아요.</li>
              <li>법령(전국 공통)으로 정확히 계산되는 것만 열었어요. 교육청·학교 규정에 따라 달라지는 값은 담당 부서에 확인하세요.</li>
              <li>계산 기준일과 근거 조문을 결과 카드 아래에 항상 적어 두었어요.</li>
            </ul>
          </VStack>
        </Card>
      </div>
    </div>
  );
}
