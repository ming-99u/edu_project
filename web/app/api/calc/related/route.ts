import { NextResponse } from "next/server";
import { listCalcRelatedPrograms } from "@/lib/db";

/**
 * 계산기 결과 아래 "내 교육청 자료" — 교육청을 바꿀 때 브라우저가 부른다.
 *
 * 계산기 화면은 배포 때 만든 HTML 이라 선택한 교육청마다 서버 HTML 을 새로 만들 수 없다. 대신 처음 화면은
 * 서버가 기본 교육청(또는 전체) 자료를 그려 두고, 사용자가 교육청을 바꾸면 이 라우트가 6행만 읽어 준다.
 * 공개 컬럼만, 공개 글만 돌려준다(개인정보 없음).
 *
 * 시간 갱신(ISR)은 끈다 — 경위·되돌리는 법: docs/isr-cache.md.
 */
export const revalidate = false;

const CATEGORIES: Record<string, string[]> = {
  welfare: ["맞춤형복지"],
  leave: ["복무·휴가", "수당·급여"],
  childcare: ["복무·휴가", "맞춤형복지"],
};

export async function GET(request: Request) {
  const url = new URL(request.url);
  const kind = url.searchParams.get("kind") ?? "welfare";
  const office = url.searchParams.get("office") ?? "";
  const categories = CATEGORIES[kind] ?? CATEGORIES.welfare;
  const items = await listCalcRelatedPrograms({ office: office || null, categories, limit: 5 }).catch(() => []);
  return NextResponse.json(
    { office, items },
    { headers: { "Cache-Control": "public, s-maxage=1800, stale-while-revalidate=86400" } },
  );
}
