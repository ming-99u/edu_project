/**
 * `/open` 화면이 브라우저로 넘기는 목록 — 화면이 쓰는 칸만 추린다(요약·기한·분야 등).
 *
 * DB 행(ProgramRow)에는 본문·해설·첨부 지문처럼 무거운 칸이 있어 그대로 넘기면 전송량이 커진다.
 * `/open`(전체)과 `/open/cat/[slug]`(분야, 2026-12-30)가 같은 함수를 쓴다 — 한쪽만 칸이 늘거나 줄어
 * 두 화면이 다른 값을 받지 않게.
 */
import type { OpenHubRow } from "@/lib/open-hub";

export function slimOpenRows(rows: OpenHubRow[]): OpenHubRow[] {
  return rows.map((row) => ({
    slug: row.slug,
    name: row.name,
    category: row.category,
    region: row.region,
    district: row.district,
    deadline: row.deadline,
    apply_end: row.apply_end,
    summary: row.summary,
    target: row.target,
  }));
}
