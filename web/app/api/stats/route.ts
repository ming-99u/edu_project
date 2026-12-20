import { NextResponse } from "next/server";
import { getProgramStats } from "@/lib/stats";
import { listSourceStatus } from "@/lib/db";

// 통계는 입력이 없는 GET 이다. 시간 갱신(ISR)을 끄고 배포 때 만든 응답을 보낸다 — 경위: docs/isr-cache.md.
// 홈·필터가 부를 때마다 RPC 를 다시 돌리지 않고, 숫자는 재배포(매일 수집 뒤)에서 갱신된다.
export const revalidate = false;

export async function GET() {
  try {
    // source_status — 어느 수집 소스가 막혔는지·언제 성공했는지 (2026-12-20). 표가 없으면 빈 목록이다.
    const [stats, sourceStatus] = await Promise.all([getProgramStats(), listSourceStatus().catch(() => [])]);
    return NextResponse.json({ ...stats, source_status: sourceStatus }, {
      headers: {
        // 라우트 자체는 5분 캐시 — 아래 CDN 헤더(s-maxage=300)와 같은 값. 뒤의 DB 읽기(publicDb)는
        // 공개 데이터 공통 30분(lib/supabase.ts PUBLIC_REVALIDATE, 상세 revalidate 와 같은 값)이다
        "Cache-Control": "public, max-age=300, s-maxage=300, stale-while-revalidate=600",
      },
    });
  } catch (err) {
    console.error("[api/stats]", err);
    return NextResponse.json({ error: "통계를 불러올 수 없습니다" }, { status: 500 });
  }
}
