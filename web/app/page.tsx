/**
 * 메인 — 서버에서 첫 목록(12건)과 통계를 미리 조회해 HTML 에 카드를 담아 보낸다.
 * 검색엔진·AI 크롤러가 자바스크립트 없이도 교직원 복지 자료 목록을 읽을 수 있게 하기 위함.
 * 필터·검색·페이지 이동은 HomeClient 가 브라우저에서 처리한다(?cat=·?q= 는 클라이언트가 읽는다).
 */
import HomeClient, { type HomeInitial } from "./HomeClient";
import { listPrograms, listLatestAndClosing, listSourceStatusForLlms } from "@/lib/db";
import { limitedSourcesNotice } from "@/lib/llms-status";
import { getProgramStats } from "@/lib/stats";
import { homeFilterKey, HOME_PAGE_SIZE } from "@/lib/home-filter";
import { SEASON_EVENTS } from "@/data/season-events";
import { upcoming, whenLabel } from "@/lib/season";
import { kstToday } from "@/lib/today";
import type { Metadata } from "next";

/**
 * 홈의 canonical — 레이아웃에서 이 화면으로 옮겨 왔다(2026-12-12).
 * 레이아웃에 두면 자기 canonical 이 없는 하위 페이지가 모두 홈을 가리켜 색인에서 빠졌다.
 * alternates 는 통째로 덮어쓰이므로 RSS 링크도 함께 적는다.
 */
export const metadata: Metadata = {
  alternates: { canonical: "/", types: { "application/rss+xml": [{ url: "/rss.xml", title: "교원모아 새 소식" }] } },
};

/**
 * 배포 때 만든 HTML 을 그대로 보낸다 (ISR 시간 갱신 없음).
 *
 * 2026-11-25 이전에는 `force-dynamic` 이라 방문자마다 서버가 이 화면 전체(카드 12개 + 통계 + 주소
 * 조건)를 다시 그렸다. 그 렌더가 Workers 무료 플랜 CPU 10ms 를 넘겨 `/` 가 503(error code: 1102)로
 * 끊겼다. 그 뒤 5분 ISR 을 거쳐, 2026-12-03 에 시간 갱신까지 껐다 — 캐시가 지난 뒤의 재생성이
 * 요청 밖에서 끝나지 못해 간헐 500 이 났기 때문이다(경위·되돌리는 법: docs/isr-cache.md).
 * 조건별 목록은 HomeClient 가 /api/programs 로 받아 덮는다.
 */
export const revalidate = false;

/** 조건 없는 첫 목록 — 주소 조건은 브라우저가 붙은 뒤 HomeClient 가 읽어 다시 불러온다 */
async function loadInitial(): Promise<HomeInitial | undefined> {
  const [list, stats, latest, sources] = await Promise.all([
    listPrograms({
      includeCommon: true,
      cat: null,
      q: "",
      region: null,
      sort: "deadline",
      pageSize: HOME_PAGE_SIZE,
      offset: "0",
    }).catch((err) => {
      console.error("[home] 첫 목록 조회 실패", err);
      return null;
    }),
    getProgramStats().catch(() => null),
    listLatestAndClosing(7).catch(() => null),
    listSourceStatusForLlms().catch(() => []),
  ]);
  if (!list) return undefined; // 실패하면 브라우저가 다시 시도한다

  const today = kstToday();
  // "이번 주" 카드 — 마감이 가까운 공고 먼저, 그다음 새로 올라온 자료. 시즌 타임라인은 가장 가까운 1건만.
  // (2026-12-02: 호봉 정기승급 1·2·3월이 카드를 다 채워 실제 마감 공고가 가려지던 문제)
  const urgent = latest
    ? [
        ...latest.closing.slice(0, 3).map((r) => ({
          kind: "closing" as const,
          title: r.fields.사업명,
          when: r.dday === 0 ? "오늘 마감" : `D-${r.dday}`,
          href: `/post/${encodeURIComponent(r.fields.슬러그 || r.id)}`,
        })),
        ...latest.fresh.slice(0, 3).map((r) => ({
          kind: "new" as const,
          title: r.fields.사업명,
          when: r.kind === "new" ? "새 자료" : "갱신",
          href: `/post/${encodeURIComponent(r.fields.슬러그 || r.id)}`,
        })),
      ].slice(0, 3)
    : [];
  const season = upcoming(SEASON_EVENTS, today, 1).map(({ entry, days }) => ({
    title: entry.event.title,
    when: whenLabel(entry),
    dday: days === 0 ? "오늘" : `D-${days}`,
  }));

  return {
    key: homeFilterKey({ category: "전체", query: "", sort: "deadline", region: "", offset: "0" }),
    records: list.records,
    next: list.offset,
    stats,
    week: latest ? { fresh: latest.freshTotal, closing: latest.closingTotal, urgent } : null,
    month: season,
    // 수집이 막힌 출처가 있으면 홈에도 한 줄 — 2027-01-02 인천 ice_labor 차단 재발
    limitedNotice: limitedSourcesNotice(sources),
  };
}

export default async function HomePage() {
  const initial = await loadInitial();
  return <HomeClient initial={initial} />;
}
