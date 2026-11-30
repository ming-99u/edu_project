/**
 * 출처 표기·문의처 정리 — 상세 페이지와 서식 다운로드 안내 페이지가 같은 말을 쓰게 한 곳에 둔다.
 *
 * 같은 값을 화면마다 다르게 다듬으면(한쪽은 "충북교육청", 다른 쪽은 "cbe_welfare") 같은 자료인데
 * 출처가 달라 보인다. DB 로우(programs)를 읽는 두 화면이 이 파일을 같이 쓴다.
 */
import { plainText } from "./site";

/** programs.source → 화면에 쓰는 출처 이름 */
export const SOURCE_LABEL: Record<string, string> = {
  cbe_welfare: "충청북도교육청 노사정책과",
  cbe_labor: "충청북도교육청 노사정책과 자료실",
  gew_welfare: "경기도교육청교직원복지센터",
  pen_welfare: "부산광역시교육청 재정과",
  pen_hr: "부산광역시교육청 인사e-커뮤니티",
  goegn_help: "구리남양주교육지원청 교육공무직원도움방",
  goe_press: "경기도교육청 보도자료",
  moe: "교육부",
};

/** 출처 코드를 화면 문구로 — 모르는 코드는 그대로 보여 준다(빈칸으로 숨기지 않는다) */
export function sourceLabel(source?: string | null): string | undefined {
  const code = (source ?? "").trim();
  if (!code) return undefined;
  return SOURCE_LABEL[code] ?? code;
}

/** "제주특별자치도" + "주택토지과" → "제주특별자치도 주택토지과". 부서명에 기관이 이미 들어 있으면 그대로 */
export function agencyLabel(provider?: string | null, agency?: string | null): string | undefined {
  const p = (provider ?? "").trim();
  const a = (agency ?? "").trim();
  if (p && a) return a.includes(p) ? a : `${p} ${a}`;
  return a || p || undefined;
}

/** 출처 문의처 표기 정리 — "기획요금과/042-715-6083||동부사업소/042-715-6661" → "기획요금과 042-715-6083, 동부사업소 042-715-6661".
 *  번호가 없는 "주민센터/-" 는 이름만 남긴다. */
export function contactText(raw: string): string {
  return plainText(raw)
    .split("||")
    .map((c) => c.trim().replace(/\/-?$/, "").replace(/\/(?=[\d(])/, " "))
    .filter(Boolean)
    .join(", ");
}
