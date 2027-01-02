/**
 * 지금 볼 수 있는 교직원 자료 모음 — `/open`
 *
 * 검색으로 들어온 사람이 "지금 뭘 확인할 수 있지"를 한 화면에서 훑고 여러 글을 눌러 나가게 하는 허브다.
 * 홈은 검색·교육청·분야로 흩어져 있고 `/latest` 는 이번 주 새 자료만 보여 준다 — 이 화면은 **지금 볼 수 있는 전체**를
 * 마감임박·교육청·분야·대상으로 나눠 보여 준다.
 *
 * 정적 캐시(Workers 무료 10ms): 목록은 배포 때 한 번만 읽어 HTML 로 만든다(revalidate=false).
 * `?cat=` 분야 필터는 브라우저가 읽어 거른다(OpenClient) — 서버 HTML 은 전체 목록 그대로다(?q=·?sort= 는 홈이 처리).
 * 2026-12-29 점검: `/open?cat=contract` 가 `/open` 과 같은 HTML 이었다 — 이제 그 분야만 보인다.
 * 2026-12-30 점검: 분야 화면의 title·description·canonical 이 `/open` 그대로였다. `?cat=<아는 분야>` 요청은
 *   middleware(lib/open-cat.ts)가 `/open/cat/[slug]`(배포 때 미리 그리는 분야 화면)로 넘겨 분야별
 *   metadata 를 달게 했다. 이 파일은 조건 없는 `/open`(전체 목록)만 맡는다.
 */
import type { Metadata } from "next";
import OpenClient from "./OpenClient";
import { slimOpenRows } from "./rows";
import { isThinListing } from "@/lib/ad-policy";
import { listOpenHubPrograms, listSourceStatusForLlms } from "@/lib/db";
import { limitedSourcesNotice } from "@/lib/llms-status";
import { buildOpenHub } from "@/lib/open-hub";
import { SITE_NAME, SITE_URL } from "@/lib/site";

// 배포 때 만든 HTML 그대로 — 시간 갱신 없음(docs/isr-cache.md)
export const revalidate = false;

const TITLE = "지금 확인할 수 있는 교직원 복지·복무 자료 총정리";
const DESCRIPTION =
  "신청 기간이 지나지 않아 지금 확인할 수 있는 교육청·교육부 교직원 자료를 한곳에 모았어요. 마감임박·시도교육청별·분야별·대상별로 나눠 보여 주니 필요한 자료를 빠르게 찾아보세요.";

export async function generateMetadata(): Promise<Metadata> {
  const rows = await listOpenHubPrograms(600).catch(() => []);
  const hub = buildOpenHub(rows);
  const thin = isThinListing(hub.total);
  return {
    ...(thin ? { robots: { index: false, follow: true } } : {}),
    title: TITLE,
    description: DESCRIPTION,
    alternates: { canonical: `${SITE_URL}/open` },
    openGraph: { images: [{ url: `${SITE_URL}/og-default.png`, width: 1200, height: 630 }], title: TITLE, description: DESCRIPTION, url: `${SITE_URL}/open`, siteName: SITE_NAME },
  };
}

export default async function OpenPage() {
  const [rows, sources] = await Promise.all([
    listOpenHubPrograms(600).catch(() => []),
    listSourceStatusForLlms().catch(() => []),
  ]);
  // 브라우저로 넘기는 목록 — 화면이 쓰는 칸만 추린다(요약·기한·분야 등)
  const slim = slimOpenRows(rows);
  return <OpenClient rows={slim} limitedNotice={limitedSourcesNotice(sources)} />;
}
