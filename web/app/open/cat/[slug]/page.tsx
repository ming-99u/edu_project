/**
 * `/open/cat/[slug]` — `/open?cat=<분야>` 요청이 보는 분야 화면 (2026-12-30).
 *
 * 왜 이 화면이 있나
 *  `/open` 은 배포 때 HTML 을 한 번 만드는 정적 화면이다(revalidate=false, docs/isr-cache.md). 서버가
 *  `searchParams` 를 읽으면 요청마다 다시 그려야 해서 Workers 무료 플랜 CPU 10ms 를 넘고 503(error 1102)이
 *  난다. 그래서 `/open` 은 `?cat=` 을 브라우저에서만 읽었고(OpenClient), 그 결과 HTML 의 `<title>`·
 *  `description`·`canonical` 은 어떤 분야로 들어와도 전체 목록 그대로였다(2026-12-30 점검 7번).
 *
 * 그래서 middleware(lib/open-cat.ts openCatPathFor)가 `?cat=<아는 분야>` 요청만 이 화면으로 넘긴다.
 *  · 6개 분야를 배포 때 미리 그린다(generateStaticParams) — 요청마다 계산하지 않는다.
 *  · 주소창은 `/open?cat=…` 그대로이고, 화면은 OpenClient 가 그린다(분야 필터·묶음 계산은 같은 함수).
 *  · metadata 는 분야별 제목·설명을 달고 canonical 은 분야 고정 주소(/category/<slug>)를 가리킨다 —
 *    같은 분야를 두 주소로 색인하지 않게.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import OpenClient from "../../OpenClient";
import { slimOpenRows } from "../../rows";
import { isThinListing } from "@/lib/ad-policy";
import { listOpenHubPrograms, listSourceStatusForLlms } from "@/lib/db";
import { limitedSourcesNotice } from "@/lib/llms-status";
import { buildOpenHub, filterRowsByCategory } from "@/lib/open-hub";
import { openCatCanonical, openCatDescription, openCatTitle } from "@/lib/open-cat";
import { CATEGORY_PAGES, categoryPageBySlug, SITE_NAME, SITE_URL } from "@/lib/site";

// 배포 때 만든 HTML 그대로 — 시간 갱신 없음(docs/isr-cache.md)
export const revalidate = false;

// 6개 분야는 배포 때 미리 그린다 — 첫 요청이 서버에서 다시 그리지 않게
export function generateStaticParams() {
  return CATEGORY_PAGES.map((page) => ({ slug: page.slug }));
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  const page = categoryPageBySlug(slug);
  if (!page) return { title: "페이지를 찾을 수 없어요", robots: { index: false, follow: true } };
  const rows = await listOpenHubPrograms(600).catch(() => []);
  const hub = buildOpenHub(filterRowsByCategory(rows, page.slug).rows);
  const thin = isThinListing(hub.total);
  const title = openCatTitle(page, hub.total);
  const description = openCatDescription(page, hub.total);
  const canonical = openCatCanonical(page);
  return {
    // 사업이 적은 분야는 얇은 목록이라 색인에서 뺀다(채워지면 자동으로 다시 색인) — /category·/open 과 같은 규칙
    ...(thin ? { robots: { index: false, follow: true } } : {}),
    title,
    description,
    alternates: { canonical },
    openGraph: {
      title,
      description,
      url: canonical,
      siteName: SITE_NAME,
      images: [{ url: `${SITE_URL}/og-default.png`, width: 1200, height: 630 }],
    },
  };
}

export default async function OpenCategoryPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const page = categoryPageBySlug(slug);
  if (!page) notFound();
  const [rows, sources] = await Promise.all([
    listOpenHubPrograms(600).catch(() => []),
    listSourceStatusForLlms().catch(() => []),
  ]);
  // 서버가 분야로 걸러 넘긴다 — 크롤러가 읽는 HTML 에도 그 분야 자료만 남는다
  const visible = filterRowsByCategory(rows, page.slug).rows;
  return <OpenClient rows={slimOpenRows(visible)} initialCat={page.slug} limitedNotice={limitedSourcesNotice(sources)} />;
}
