"use client";

/**
 * `/open` 화면 — 서버가 미리 그린 목록(rows)을 받아 그리고, 주소의 `?cat=` 이 있으면 그 분야만 남긴다.
 *
 * 2026-12-29 점검: `/open?cat=contract` 가 `/open` 과 같은 HTML 이었다 — `?cat=` 을 읽지 않았다.
 * 2026-12-30 점검: `/open` 은 정적 화면이라 `?cat=` 이 붙은 HTML 의 title·canonical 이 전체 목록 그대로였다.
 *   middleware 가 `?cat=<아는 분야>` 를 `/open/cat/[slug]`(배포 때 미리 그리는 분야 화면)로 넘기고,
 *   그 화면이 initialCat 을 준다 — 첫 그림(서버 HTML)부터 그 분야만 보이고 metadata 도 분야 기준이다.
 * 주소 조건은 브라우저에서만 읽는다(app/useUrlParams.ts) — `useSearchParams()` 는 정적 페이지의
 * 서버 HTML 에서 목록을 떼어 내 검색엔진·AI 크롤러가 못 읽게 된다. 그래서 첫 그림은 전체 목록(서버 그대로)이고
 * 브라우저가 붙은 뒤 주소를 읽어 분야를 거른다. 거르는 계산(buildOpenHub)은 같은 순수 함수를 다시 쓴다.
 */
import { Breadcrumbs, BreadcrumbItem } from "@astryxdesign/core/Breadcrumbs";
import { Badge } from "@astryxdesign/core/Badge";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import Link from "next/link";
import { useMemo } from "react";
import { useUrlParams } from "../useUrlParams";
import AdGate from "@/components/AdGate";
import NoAds from "@/components/NoAds";
import OpenSearch from "@/components/OpenSearch";
import { isThinListing } from "@/lib/ad-policy";
import { buildOpenHub, filterRowsByCategory, type OpenHubItem, type OpenHubRow } from "@/lib/open-hub";
import { CATEGORY_PAGES } from "@/lib/site";
import { categoryLabel } from "@/lib/constants";
import { kstToday } from "@/lib/deadline";

const CATEGORY_SLUG: Record<string, string> = Object.fromEntries(
  CATEGORY_PAGES.map((page) => [page.category, page.slug])
);

function ItemList({ items, empty }: { items: OpenHubItem[]; empty: string }) {
  if (!items.length) return <Text as="p" color="secondary" className="mt-2">{empty}</Text>;
  return (
    <ul className="mt-3 divide-y divide-[var(--border)]">
      {items.map((item) => (
        <li key={item.slug} className="py-3">
          <div className="flex items-start justify-between gap-3">
            <Link
              href={`/post/${encodeURIComponent(item.slug)}`}
              className="min-w-0 text-[15px] font-semibold leading-snug text-[var(--text)] underline-offset-2 hover:underline"
            >
              {item.name}
            </Link>
            {/* 배지가 flex 로 줄어들면 '오늘 마감'·'D-1' 이 "오늘 …"·"D…" 로 잘렸다(2026-12-10, 390px 실측 cw 41/sw 50).
                줄어들지 않는 칸으로 감싸 제목만 줄바꿈되게 한다 */}
            <span className="shrink-0">
              <Badge
                variant={item.days !== null && item.days <= 7 ? "error" : "neutral"}
                label={item.dday}
              />
            </span>
          </div>
          <p className="mt-1 text-[12.5px] text-[var(--text-subtle)]">
            {[item.region, item.category ? categoryLabel(item.category) : null].filter(Boolean).join(" · ")}
          </p>
        </li>
      ))}
    </ul>
  );
}

export default function OpenClient({ rows, initialCat, limitedNotice }: { rows: OpenHubRow[]; initialCat?: string | null; limitedNotice?: string | null }) {
  // 주소 조건(?cat=)은 브라우저에서만 읽는다 — 첫 렌더(서버 HTML)는 빈 조건 = 전체 목록 그대로.
  // 분야 화면(/open/cat/[slug])은 initialCat 을 주므로 서버 HTML 부터 그 분야만 그린다.
  const [params] = useUrlParams();
  const cat = params.get("cat") || initialCat || null;
  const { rows: visibleRows, page: catPage } = useMemo(() => filterRowsByCategory(rows, cat), [rows, cat]);
  const hub = useMemo(() => buildOpenHub(visibleRows), [visibleRows]);
  const thin = isThinListing(hub.total);
  const month = Number(kstToday().slice(5, 7));

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      {thin && <NoAds />}
      <Breadcrumbs label="경로" separator="›" variant="supporting">
        <BreadcrumbItem href="/">홈</BreadcrumbItem>
        {catPage ? (
          <>
            <BreadcrumbItem href="/open">지금 볼 수 있는 자료</BreadcrumbItem>
            <BreadcrumbItem isCurrent>{catPage.label}</BreadcrumbItem>
          </>
        ) : (
          <BreadcrumbItem isCurrent>지금 볼 수 있는 자료</BreadcrumbItem>
        )}
      </Breadcrumbs>

      <header className="mt-4 mb-8">
        <Heading level={1}>
          {month}월, 지금 확인할 수 있는 {catPage ? `${catPage.label} ` : ""}교직원 자료 {hub.total}건
        </Heading>
        <Text as="p" display="block" color="secondary" className="mt-2">
          {/* 지침·매뉴얼은 신청 기간이 없는 게 정상이라 '지나지 않은 자료'와 함께 모은다(2026-12-12) */}
          {hub.material > 0
            ? "신청 기간이 지나지 않은 자료와, 신청 기간이 없는 지침·자료를 함께 모았어요."
            : "신청 기간이 지나지 않은 자료만 모았어요."}{" "}
          {/* 묶음을 겹치지 않게 나눈다 — 오늘 마감을 '7일 안 마감'에 또 세면 합계가 총계와 안 맞는다(2026-12-10) */}
          {[
            `오늘 마감 ${hub.todayCount}건`,
            `7일 안 마감 ${hub.withinWeek}건`,
            hub.later ? `그 뒤 마감 ${hub.later}건` : null,
            `상시 ${hub.always}건`,
            hub.material ? `지침·자료 ${hub.material}건` : null,
            hub.unknown ? `기간 확인 ${hub.unknown}건` : null,
            hub.pastClaim.length ? `청구 마감 지남 ${hub.pastClaim.length}건` : null,
          ]
            .filter(Boolean)
            .join(" · ")}
          . 매일 새로 수집해 반영합니다.
        </Text>
        {limitedNotice && (
          <Text as="p" display="block" color="secondary" className="mt-2 text-[13px]">
            {limitedNotice}
          </Text>
        )}
        {catPage && (
          <Text as="p" display="block" color="secondary" className="mt-2">
            <strong>{catPage.label}</strong> 분야 자료만 모아 보는 중이에요.{" "}
            <Link href="/open" className="text-[var(--accent-dark)] underline underline-offset-2">
              전체 분야 보기
            </Link>
            {" · "}
            <Link href={`/category/${catPage.slug}`} className="text-[var(--accent-dark)] underline underline-offset-2">
              {catPage.label} 분야 페이지
            </Link>
          </Text>
        )}
        {/* 목록 화면에서도 검색 — 결과는 홈이 그리므로 이 상자는 주소(`/?q=`)만 넘긴다 (2026-12-20) */}
        <div className="mt-5 max-w-xl">
          <OpenSearch />
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <Link href="/?sort=deadline" className="text-sm font-semibold text-[var(--accent-dark)] underline underline-offset-2">
            전체 목록에서 조건으로 찾기 →
          </Link>
          <span className="text-[var(--text-subtle)]">·</span>
          <Link href="/latest" className="text-sm text-[var(--text-subtle)] underline underline-offset-2">
            이번 주 새 자료
          </Link>
          <span className="text-[var(--text-subtle)]">·</span>
          <Link href="/calculator" className="text-sm text-[var(--text-subtle)] underline underline-offset-2">
            계산기 모음
          </Link>
        </div>
      </header>

      <section className="mb-10" aria-labelledby="open-closing">
        <div className="flex items-end justify-between gap-3">
          <Heading level={2} id="open-closing">7일 안에 마감하는 자료</Heading>
          <Text as="span" size="sm" color="secondary">{hub.closingSoon.length}건</Text>
        </div>
        <Card elevation="low" padding={5} className="mt-3">
          <ItemList items={hub.closingSoon.slice(0, 12)} empty="7일 안에 마감하는 자료가 아직 없어요." />
          {hub.closingSoon.length > 12 && (
            <p className="mt-3 text-sm">
              <Link href="/?sort=deadline" className="text-[var(--accent-dark)] underline underline-offset-2">
                마감임박순 전체 목록 보기 →
              </Link>
            </p>
          )}
        </Card>
      </section>

      {!thin && (
        <div className="mb-10">
          <AdGate surface="grid" slot="list-feed" className="ad-banner-wrap ad-infeed" />
        </div>
      )}

      <section className="mb-10" aria-labelledby="open-region">
        <Heading level={2} id="open-region">교육청으로 보기</Heading>
        <p className="mt-1 text-[13.5px] text-[var(--text-subtle)]">교육청별 허브에서 그 교육청 자료와 전국 공통 자료를 함께 볼 수 있어요.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          {hub.regions.map((region) =>
            region.name === "전국" ? (
              <Link key={region.name} href="/?sort=deadline" className="rounded-full border border-[var(--border)] px-3 py-1.5 text-[13px]">
                전국 공통 <strong>{region.count}</strong>
              </Link>
            ) : (
              <Link
                key={region.name}
                href={`/region/${encodeURIComponent(region.name)}`}
                className="rounded-full border border-[var(--border)] px-3 py-1.5 text-[13px] hover:border-[var(--accent)]"
              >
                {region.name} <strong>{region.count}</strong>
              </Link>
            )
          )}
        </div>
      </section>

      <section className="mb-10" aria-labelledby="open-category">
        <Heading level={2} id="open-category">분야로 보기</Heading>
        <div className="mt-3 flex flex-wrap gap-2">
          {hub.categories.map((category) => {
            const slug = CATEGORY_SLUG[category.name];
            const href = slug ? `/category/${slug}` : `/?cat=${encodeURIComponent(category.name)}&all=1`;
            return (
              <Link
                key={category.name}
                href={href}
                className={`rounded-full border px-3 py-1.5 text-[13px] ${
                  catPage && category.name === catPage.category
                    ? "border-[var(--accent)] font-semibold"
                    : "border-[var(--border)]"
                }`}
              >
                {categoryLabel(category.name)} <strong>{category.count}</strong>
              </Link>
            );
          })}
        </div>
      </section>

      {hub.targets.length > 0 && (
        <section className="mb-10" aria-labelledby="open-target">
          <Heading level={2} id="open-target">대상으로 보기</Heading>
          <div className="mt-3 flex flex-wrap gap-2">
            {hub.targets.map((target) => (
              <Link
                key={target.name}
                href={`/?q=${encodeURIComponent(target.name)}&sort=deadline`}
                className="rounded-full border border-[var(--border)] px-3 py-1.5 text-[13px] hover:border-[var(--accent)]"
              >
                {target.name} <strong>{target.count}</strong>
              </Link>
            ))}
          </div>
        </section>
      )}

      {/* 신청 기간이 없는 지침·매뉴얼·운영계획 — '기간 확인'에 몰아 두면 "아직 신청 가능"으로 읽힌다.
          자료 성격을 먼저 밝히고 목록을 따로 둔다(2026-12-12) */}
      {hub.material > 0 && (
        <section className="mb-10" aria-labelledby="open-material">
          <div className="flex items-end justify-between gap-3">
            <Heading level={2} id="open-material">
              지침·매뉴얼 (신청 기간 없음)
            </Heading>
            <Text as="span" size="sm" color="secondary">
              {hub.material}건
            </Text>
          </div>
          <Card elevation="low" padding={5} className="mt-3">
            <Text as="p" size="sm" color="secondary">
              신청하는 공고가 아니라 기준·절차를 확인하는 자료예요. 점수·기간·서류를 확인할 때 펼쳐 보세요.
              신청 기간이 적힌 공고는 위 마감임박 목록에 있습니다.
            </Text>
            <ItemList items={hub.materialItems.slice(0, 12)} empty="" />
            {hub.material > 12 && (
              <p className="mt-3 text-sm">
                <Link href="/?sort=deadline" className="text-[var(--accent-dark)] underline underline-offset-2">
                  나머지 {hub.material - 12}건은 전체 목록에서 보기 →
                </Link>
              </p>
            )}
          </Card>
        </section>
      )}

      {/* 지침에 적힌 청구 마감이 지난 자료 — '기간 확인'에 몰아 두면 아직 신청할 수 있는 것처럼 읽힌다.
          지우지 않고 따로 보여 주되, 마감이 지났음을 먼저 밝힌다(2026-12-11) */}
      {hub.pastClaim.length > 0 && (
        <section className="mb-10" aria-labelledby="open-past-claim">
          <div className="flex items-end justify-between gap-3">
            <Heading level={2} id="open-past-claim">
              청구 마감이 지난 자료
            </Heading>
            <Text as="span" size="sm" color="secondary">
              {hub.pastClaim.length}건
            </Text>
          </div>
          <Card elevation="low" padding={5} className="mt-3">
            <Text as="p" size="sm" color="secondary">
              지침에 적힌 청구·신청 마감일이 이미 지난 자료예요. 올해 점수·비용 청구는 끝났을 수 있으니, 제도 내용과
              내년 일정을 확인하는 참고용으로 보세요.
            </Text>
            <ItemList items={hub.pastClaim.slice(0, 12)} empty="" />
          </Card>
        </section>
      )}

      <section aria-labelledby="open-all">
        <div className="flex items-end justify-between gap-3">
          <Heading level={2} id="open-all">마감임박순 전체</Heading>
          <Link href="/?sort=deadline" className="text-sm text-[var(--accent-dark)] underline underline-offset-2">전체 보기 →</Link>
        </div>
        <Card elevation="low" padding={5} className="mt-3">
          <ItemList items={hub.all.slice(0, 30)} empty="아직 등록된 자료가 없어요." />
          {hub.all.length > 30 && (
            <p className="mt-3 text-sm">
              <Link href="/?sort=deadline" className="text-[var(--accent-dark)] underline underline-offset-2">
                나머지 {hub.all.length - 30}건은 전체 목록에서 보기 →
              </Link>
            </p>
          )}
        </Card>
        <p className="mt-4 text-[13px] text-[var(--text-subtle)]">
          목록에 없는 자료도 있어요. <Link href="/calculator" className="underline underline-offset-2">계산기</Link>로 연가·육아시간·복지점수를 확인하거나{" "}
          <Link href="/community" className="underline underline-offset-2">실무 팁 게시판</Link>에서 실제 처리 경험을 볼 수 있어요.
        </p>
      </section>
    </div>
  );
}
