/**
 * 내년 대비 허브 — `{다음 해}년 교직원 복지·복무, 무엇이 달라지나요` (2026-12-04).
 *
 * 교직원 제도는 해마다 '교육청 운영계획'으로 숫자가 바뀐다(맞춤형복지 점수, 임금협약, 복무 지침).
 * 그 발표 시점이 교육청마다 달라, 연말·연초에 "내년엔 어떻게 바뀌지"를 찾는 사람이 많다.
 * 연도는 lib/next-year.ts 가 계산하므로 코드에 연도를 박지 않는다.
 *
 * 원칙
 *  · 숫자를 지어내지 않는다 — 아직 발표 전이면 '발표 예정'으로 두고 확인 시점을 적는다.
 *  · 법령·규칙으로 이미 정해진 일정(1월 1일 호봉 승급, 1·7월 정근수당)은 '확정'으로 표시한다.
 */
import { Breadcrumbs, BreadcrumbItem } from "@astryxdesign/core/Breadcrumbs";
import type { Metadata } from "next";
import { Badge } from "@astryxdesign/core/Badge";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import Link from "next/link";
import { nextYearInfo, nextYearLead } from "@/lib/next-year";
import { SITE_NAME, SITE_URL } from "@/lib/site";
import { kstToday } from "@/lib/today";

export const revalidate = false;

interface Row {
  item: string;
  status: "confirmed" | "pending";
  what: string;
  when: string;
  href?: string;
  linkLabel?: string;
}

function rowsFor(year: number): Row[] {
  return [
    {
      item: "맞춤형복지 점수·배정액",
      status: "pending",
      what: `${year}년 맞춤형복지 배정 점수와 1점당 금액은 교육청별 운영계획으로 정해져요. 같은 조건이라도 교육청마다 다릅니다.`,
      when: "교육청별 2~3월 운영계획 발표 — 발표된 교육청부터 계산기에 반영.",
      href: "/calculator/welfare",
      linkLabel: "내 복지점수 계산",
    },
    {
      item: "호봉 승급",
      status: "confirmed",
      what: `${year}년에도 호봉 승급은 1월 1일자로 이뤄져요(승급 기간이 도래한 경우). 승급 뒤 첫 급여부터 반영됩니다.`,
      when: "매년 1월 1일 — 확정된 규칙.",
      href: "/timeline",
      linkLabel: "시즌 타임라인 보기",
    },
    {
      item: "정근수당·성과상여금",
      status: "confirmed",
      what: `정근수당은 1월과 7월 25일에 지급돼요(지급일이 휴일이면 앞당김). ${year}년 성과상여금 지급 시기·차등률은 교육청 계획으로 정해집니다.`,
      when: "정근수당 지급일은 확정 · 성과상여금은 연초 교육청 계획.",
      href: "/category/pay",
      linkLabel: "수당·급여 자료 보기",
    },
    {
      item: "교육공무직 임금·수당",
      status: "pending",
      what: `${year}년 교육공무직원 임금은 교육청과 노동조합의 임금협약으로 정해져요. 처우개선분 반영 시점도 협약에 따릅니다.`,
      when: "연초 임금협약 타결 — 교육청별 공고로 반영.",
      href: "/category/contract",
      linkLabel: "기간제·교육공무직 자료",
    },
    {
      item: "연가·병가·특별휴가",
      status: "pending",
      what: `${year}년 연가 일수와 특별휴가 종류는 지방공무원 복무규정·교육청 지침 개정에 따라 달라져요. 새내기도약휴가·장기재직휴가처럼 최근 신설된 제도도 있습니다.`,
      when: "법령·지침 개정 시 시행 — 개정판 지침이 올라오면 목록에 반영.",
      href: "/calculator/leave",
      linkLabel: "연가 일수 계산",
    },
    {
      item: "육아시간·육아휴직",
      status: "pending",
      what: `자녀 1명당 육아시간(36개월)과 육아휴직 기간은 법령 기준이에요. ${year}년 확대 여부는 국회·정부 발표를 확인해야 합니다.`,
      when: "법 개정 시 시행 — 확정되면 계산기 기준값을 갱신.",
      href: "/calculator/childcare-time",
      linkLabel: "육아시간 계산",
    },
    {
      item: "교육청별 2027년 지침",
      status: "pending",
      what: `${year}년 맞춤형복지·복무 지침이 교육청 게시판에 차례로 올라옵니다. 새 지침은 수집·정리 뒤 자료 목록에 자동으로 붙어요.`,
      when: "연초부터 교육청 게시판 — 매일 아침 수집.",
      href: "/open",
      linkLabel: "지금 볼 수 있는 자료 전체",
    },
  ];
}

function metadataFor(year: number): Metadata {
  const title = `${year}년 교직원 복지·복무, 무엇이 달라지나요`;
  const description = `${year}년 맞춤형복지 점수·호봉 승급·정근수당·교육공무직 임금·연가·육아시간이 어떻게 정해지는지, 확정된 일정과 아직 발표 전인 항목을 구분해 정리했어요.`;
  return {
    title,
    description,
    alternates: { canonical: `${SITE_URL}/next-year` },
    openGraph: { title, description, url: `${SITE_URL}/next-year`, siteName: SITE_NAME, locale: "ko_KR", images: [{ url: `${SITE_URL}/og-default.png`, width: 1200, height: 630 }] },
  };
}

export async function generateMetadata(): Promise<Metadata> {
  return metadataFor(nextYearInfo().year);
}

export default function NextYearPage() {
  const { year, phase } = nextYearInfo();
  const rows = rowsFor(year);
  const today = kstToday();

  return (
    <div className="mx-auto max-w-4xl px-4 py-8">
      <div className="mb-4">
        <Breadcrumbs label="경로" separator="›" variant="supporting">
          <BreadcrumbItem href="/">홈</BreadcrumbItem>
          <BreadcrumbItem isCurrent>{year}년 대비</BreadcrumbItem>
        </Breadcrumbs>
      </div>

      <header className="mb-8">
        <Heading level={1}>{year}년, 교직원 복지·복무 무엇이 달라지나요</Heading>
        <Text as="p" display="block" color="secondary" className="mt-2 max-w-2xl text-[15px] leading-[1.75]">{nextYearLead(phase, year)}</Text>
        <Text as="p" display="block" color="secondary" className="mt-2 text-[13.5px]">
          {today} 기준 · 이 페이지는 매년 11월에 다음 해 기준으로 자동으로 바뀝니다.
        </Text>
      </header>

      <div className="mb-6 flex flex-wrap items-center gap-2 text-[13.5px]">
        <Badge variant="info" label="확정" />
        <span className="text-[var(--text-muted)]">이미 법령·규칙으로 정해진 것</span>
        <Badge variant="neutral" label="발표 예정" />
        <span className="text-[var(--text-muted)]">교육청 계획·협약으로 정해지는 것</span>
      </div>

      <div className="space-y-3">
        {rows.map((r) => (
          <Card key={r.item} elevation="low" padding={5}>
            <div className="flex flex-wrap items-center gap-2">
              <Heading level={2} className="text-[17px]">{r.item}</Heading>
              <Badge variant={r.status === "confirmed" ? "info" : "neutral"} label={r.status === "confirmed" ? "확정" : "발표 예정"} />
            </div>
            <p className="mt-2 text-[14.5px] leading-relaxed text-[var(--text-muted)]">{r.what}</p>
            <p className="mt-1.5 text-[13px] text-[var(--text-subtle)]">확인 시점: {r.when}</p>
            {r.href && (
              <p className="mt-2 text-[13.5px]">
                <Link href={r.href} className="font-semibold text-[var(--accent-dark)] underline underline-offset-2">
                  {r.linkLabel ?? "관련 자료"} →
                </Link>
              </p>
            )}
          </Card>
        ))}
      </div>

      <Card variant="muted" padding={5} className="mt-8">
        <p className="text-[13.5px] leading-relaxed text-[var(--text-muted)]">
          교육청 계획이 발표되면 계산기 기준값과 자료 목록에 먼저 반영하고 이 페이지를 갱신해요. 틀린 내용을 발견하면{" "}
          <Link href="/contact" className="font-semibold text-[var(--accent-dark)] underline underline-offset-2">오류 신고</Link>
          로 알려 주세요.
        </p>
      </Card>
    </div>
  );
}
