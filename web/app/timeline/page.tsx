/**
 * 학기·시즌 마감 타임라인 (/timeline).
 *
 * 교직원 일정은 학기·보수 지급·청구 마감이 축이다. 여기에는 **근거가 확인된 공식 일정만** 싣는다
 * (data/season-events.ts 의 basis 가 필수). 날짜를 추정해 넣으면 그 날짜를 믿고 움직이는 사람이 생긴다.
 */
import { Breadcrumbs, BreadcrumbItem } from "@astryxdesign/core/Breadcrumbs";
import { Banner } from "@astryxdesign/core/Banner";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import type { Metadata } from "next";
import TimelineBoard from "@/components/TimelineBoard";
import { SEASON_EVENTS } from "@/data/season-events";
import { expand } from "@/lib/season";
import { SITE_NAME, SITE_URL } from "@/lib/site";
import { kstToday } from "@/lib/today";
import { latestProgramCheckedAt } from "@/lib/db";

// 배포 때 만든 HTML 을 그대로 보낸다 — 시간 갱신(ISR) 없음(docs/isr-cache.md).
export const revalidate = false;

const TITLE = "교직원 시즌 타임라인 — 승급·정근수당·명절휴가비·청구 마감";
const DESCRIPTION =
  "호봉 승급(매월 1일), 정근수당(1·7월), 명절휴가비(설날·추석), 육아시간·연가 보상 확인, 교육청 맞춤형복지 청구 마감까지 — 근거가 확인된 교직원 일정만 모아 이번 달·다음 달·연간으로 보여 드려요.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: `${SITE_URL}/timeline` },
  openGraph: { images: [{ url: `${SITE_URL}/og-default.png`, width: 1200, height: 630 }], title: TITLE, description: DESCRIPTION, url: `${SITE_URL}/timeline`, siteName: SITE_NAME, locale: "ko_KR" },
};

/** 근거(법령·지침) 확인일 — 이 일정표의 내용을 마지막으로 확인한 날 */
const VERIFIED_AT = "2026-11-30";

export default async function TimelinePage() {
  const today = kstToday();
  // 자료를 마지막으로 다시 확인한 날 — 근거 확인일과 따로 보여 준다(2026-12-12 점검)
  const checkedAt = await latestProgramCheckedAt().catch(() => null);
  const entries = SEASON_EVENTS.flatMap(expand);

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <div className="mx-auto max-w-5xl px-4 py-10">
        <Breadcrumbs label="경로" separator="›" variant="supporting">
          <BreadcrumbItem href="/">홈</BreadcrumbItem>
          <BreadcrumbItem isCurrent>시즌 타임라인</BreadcrumbItem>
        </Breadcrumbs>

        <header className="mb-6 mt-4">
          <Heading level={1}>{TITLE}</Heading>
          <Text as="p" display="block" color="secondary" className="mt-2 max-w-3xl text-[15px] leading-[1.75]">{DESCRIPTION}</Text>
          <Text as="p" display="block" size="sm" color="secondary" className="mt-2">
            2026년 기준 · 근거 확인 {VERIFIED_AT} · 근거가 확인된 {SEASON_EVENTS.length}건만 실었어요.
            {checkedAt && ` 자료는 ${checkedAt}까지 다시 수집했어요.`}
          </Text>
        </header>

        <div className="mb-6">
          <Banner
            status="info"
            title="날짜가 적혀 있지 않은 일정은 비워 두었어요"
            description="보수 지급일처럼 기관마다 다른 것은 '1월 중'으로 표시하고, 설날·추석은 음력 기준으로만 적었습니다. 정확한 날짜는 소속 기관 안내를 확인하세요."
          />
        </div>

        <TimelineBoard entries={entries} today={today} />
      </div>
    </div>
  );
}
