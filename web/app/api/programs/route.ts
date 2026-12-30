import { NextRequest, NextResponse } from "next/server";
import { listPrograms } from "@/lib/db";
import { corsHeaders, guardOffsetTraversal } from "@/lib/api-guard";
import { pageSizeOf } from "@/lib/api-params";
import { normalizeSido } from "@/lib/regions";
import { CATEGORIES, audienceByKey } from "@/lib/constants";

export async function GET(req: NextRequest) {
  const { searchParams } = new URL(req.url);
  const cat = searchParams.get("cat") || "전체";
  const q = searchParams.get("q") || "";
  const region = searchParams.get("region") || "";
  const sort = searchParams.get("sort") || "deadline";
  // pageSize 와 limit 은 같은 뜻 — 다른 사이트에서 익힌 파라미터로도 같은 결과가 나오게 (2026-12-30)
  const pageSize = pageSizeOf(searchParams, 30, 100);
  const offset = searchParams.get("offset") || "";
  const audience = audienceByKey(searchParams.get("aud"))?.key ?? null;

  // 허용 목록 검증
  const validCat =
    cat !== "전체" && (CATEGORIES as readonly string[]).includes(cat) ? cat : null;
  const validRegion = normalizeSido(region);

  // 잦은 offset 순회 차단 — DB 를 읽기 전에 끝낸다. offset 0(첫 장·필터 변경)은 세지 않는다.
  const limit = guardOffsetTraversal(req, Number.parseInt(offset || "0", 10) || 0);
  if (!limit.ok) {
    return NextResponse.json(
      { error: "요청이 너무 잦습니다. 잠시 뒤 다시 시도해 주세요", code: "RATE_LIMITED" },
      {
        status: 429,
        headers: { ...corsHeaders(req), "Retry-After": String(limit.retryAfter), "Cache-Control": "no-store" },
      }
    );
  }

  try {
    const data = await listPrograms({
      includeCommon: searchParams.get("common") === "1",
      cat: validCat,
      q,
      region: validRegion,
      sort,
      pageSize,
      offset,
      audience,
    });

    return NextResponse.json(data, {
      headers: { ...corsHeaders(req), "Cache-Control": "public, s-maxage=3600, stale-while-revalidate=86400" },
    });
  } catch (err) {
    console.error("[api/programs]", err);
    const message = err instanceof Error ? err.message : String(err);
    const unavailable = /gateway timeout|fetch failed|timed out|timeout/i.test(message);
    return NextResponse.json(
      {
        error: unavailable
          ? "자료 서버가 응답하지 않습니다. Supabase 프로젝트 상태를 확인해 주세요."
          : "데이터를 불러올 수 없습니다",
        code: unavailable ? "DATA_PROVIDER_UNAVAILABLE" : "PROGRAMS_QUERY_FAILED",
      },
      { status: unavailable ? 503 : 500, headers: { "Retry-After": "30" } }
    );
  }
}
