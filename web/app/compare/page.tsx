/**
 * 비교 페이지 목록 (/compare).
 *
 * 목록·계산기에서 "왜 우리 교육청은 다르지" 로 이어지는 자리. 각 비교 페이지는 표와 근거를 갖고 있어
 * 검색·AI 답변에 인용되기 쉽고, 그 답에서 계산기·자료로 들어오는 길이 된다.
 */
import { Breadcrumbs, BreadcrumbItem } from "@astryxdesign/core/Breadcrumbs";
import { Badge } from "@astryxdesign/core/Badge";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import type { Metadata } from "next";
import Link from "next/link";
import { COMPARE_PAGES } from "@/lib/compare-pages";
import { latestProgramCheckedAt } from "@/lib/db";
import { SITE_NAME, SITE_URL } from "@/lib/site";

const TITLE = "교직원 복지·복무 비교 — 교육청별 점수·신분별 제도·휴가 기준";
const DESCRIPTION =
  "교육청별 맞춤형복지 배정 점수, 정규교원과 기간제교원의 복지·복무 차이, 연가와 병가의 기준을 표로 비교합니다. 법령과 교육청 지침 원문에서 확인한 값만 담았어요.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: `${SITE_URL}/compare` },
  openGraph: { images: [{ url: `${SITE_URL}/og-default.png`, width: 1200, height: 630 }], title: TITLE, description: DESCRIPTION, url: `${SITE_URL}/compare`, siteName: SITE_NAME, locale: "ko_KR" },
};

// 배포 때 만든 HTML 을 그대로 보낸다 — 시간 갱신(ISR) 없음(docs/isr-cache.md).
export const revalidate = false;

export default async function CompareIndexPage() {
  // 자료를 마지막으로 다시 확인한 날 — 근거 확인일(badge)은 내용의 기준일이라 따로 둔다(2026-12-12)
  const checkedAt = await latestProgramCheckedAt().catch(() => null);
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <div className="mx-auto max-w-3xl px-4 py-10">
        <Breadcrumbs label="경로" separator="›" variant="supporting">
          <BreadcrumbItem href="/">홈</BreadcrumbItem>
          <BreadcrumbItem isCurrent>비교</BreadcrumbItem>
        </Breadcrumbs>

        <header className="mb-8 mt-4">
          <Heading level={1}>교직원 복지·복무 비교</Heading>
          <Text as="p" display="block" color="secondary" className="mt-2 max-w-2xl text-[15px] leading-[1.75]">
            {DESCRIPTION}
          </Text>
          {checkedAt && (
            <Text as="p" display="block" size="sm" color="secondary" className="mt-2">
              자료는 {checkedAt}까지 다시 확인했어요. 각 글의 <strong>확인일</strong>은 그 표의 근거(법령·지침
              원문)를 마지막으로 확인한 날이라, 자료 수집일과 다를 수 있어요.
            </Text>
          )}
        </header>

        <div className="space-y-3">
          {COMPARE_PAGES.map((page) => (
            <Link key={page.slug} href={`/compare/${page.slug}`} className="block">
              <Card elevation="low" padding={5} className="card-hover">
                <div className="flex flex-wrap items-center gap-2">
                  <Heading level={2}>{page.title}</Heading>
                  <Badge variant="info" label={`근거 확인 ${page.updated}`} />
                </div>
                <Text as="p" display="block" color="secondary" className="mt-2">
                  {page.intro[0]}
                </Text>
                <Text as="p" display="block" size="sm" color="secondary" className="mt-2">
                  {page.description}
                </Text>
              </Card>
            </Link>
          ))}
        </div>

        <Card variant="muted" padding={5} className="mt-8">
          <Heading level={2}>이렇게 만들었어요</Heading>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-[var(--text-muted)]">
            <li>법령(「지방공무원 복무규정」)과 교육청 업무처리 지침 원문에서 확인한 값만 실었어요.</li>
            <li>확인하지 못한 칸은 &lsquo;확인 필요&rsquo; 또는 &lsquo;참고&rsquo;로 표시했어요 — 확인한 값처럼 보이게 하지 않았어요.</li>
            <li>숫자는 계산기와 같은 자료(lib/calc-welfare.ts 등)에서 가져와 서로 어긋나지 않게 했어요.</li>
          </ul>
        </Card>
      </div>
    </div>
  );
}
