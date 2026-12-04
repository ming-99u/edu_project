/**
 * 메인 목록 조회 조건 — 서버(첫 렌더링)와 브라우저(필터 변경)가 똑같은 문자열을 만들어야
 * 브라우저가 서버에서 받은 첫 목록을 다시 불러오지 않는다.
 */
export const HOME_PAGE_SIZE = 12;

export interface HomeFilter {
  category: string;
  query: string;
  sort: string;
  region: string;
  offset: string;
  /** 대상 필터 (교원 / 기간제교원 / 교육공무직 / 행정직) — 없으면 빈 문자열 */
  audience?: string;
}

export function homeFilterKey(f: HomeFilter): string {
  const p = new URLSearchParams({ cat: f.category, q: f.query, sort: f.sort, pageSize: String(HOME_PAGE_SIZE), common: "1" });
  if (f.region) p.set("region", f.region);
  if (f.audience) p.set("aud", f.audience);
  if (f.offset) p.set("offset", f.offset);
  return p.toString();
}
