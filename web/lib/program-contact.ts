/**
 * 출처 표기·문의처 정리 — 상세 페이지와 서식 다운로드 안내 페이지가 같은 말을 쓰게 한 곳에 둔다.
 *
 * 같은 값을 화면마다 다르게 다듬으면(한쪽은 "충북교육청", 다른 쪽은 "cbe_welfare") 같은 자료인데
 * 출처가 달라 보인다. DB 로우(programs)를 읽는 두 화면이 이 파일을 같이 쓴다.
 */
import { plainText } from "./site";

/** programs.source → 화면에 쓰는 출처 이름
 *
 * 2026-12-07: 표에 없는 코드(pen_job·gne_job 등)가 화면에 **내부 키 그대로** 나갔다 —
 * "출처: pen_job", "pen_job 자료 기준입니다", "pen_job 공식 사이트가 열리고".
 * 수집 소스(pipeline/src/edu_data/sources/__init__.py)의 코드를 전부 여기서 기관 이름으로 바꾼다.
 * tests/source-label.test.cjs 가 수집 소스 목록과 이 표를 대조하니, 소스를 더하면 여기도 같이 고친다.
 */
export const SOURCE_LABEL: Record<string, string> = {
  cbe_welfare: "충청북도교육청 노사정책과",
  cbe_labor: "충청북도교육청 노사정책과 자료실",
  gew_welfare: "경기도교육청교직원복지센터",
  pen_welfare: "부산광역시교육청 재정과",
  pen_hr: "부산광역시교육청 인사e-커뮤니티",
  ice_labor: "인천광역시교육청 노사협력과 자료실",
  goegn_help: "구리남양주교육지원청 교육공무직원도움방",
  gne_biz: "경상남도교육청 노사협력과 자료실",
  sen_welfare: "서울특별시교육청 노사협력담당관",
  jje_hr: "제주특별자치도교육청 총무과 자료실",
  jbe_budget: "전북특별자치도교육청 재무과 부서자료실",
  pen_job: "부산광역시교육청 학교인력채용",
  gne_job: "경상남도교육청 교육공무직원 채용시험",
  goe_press: "경기도교육청 보도자료",
  moe: "교육부",
};

/** 지금 수집 중인 소스 코드 — pipeline/src/edu_data/sources/__init__.py 의 SOURCES 와 같은 목록.
 *
 * 2026-12-27: 전북 재무과(jbe_budget) 은퇴로 13곳 → 12곳. SOURCE_LABEL 에는 은퇴한 goe_press·
 * jbe_budget 도 남겨 둔다(옛 글·기록의 출처 표시용). 대신 수집 상태(edu_source_status)를 읽을 때는
 * 이 목록에 있는 소스만 보여 준다 — 은퇴한 소스의 과거 행("연속 21일 실패")이 /llms.txt·/api/stats·
 * /admin 에 계속 남지 않게. tests/source-label.test.cjs 가 파이프라인 레지스트리와 대조한다.
 */
export const ACTIVE_SOURCES = new Set([
  "cbe_welfare", "cbe_labor", "gew_welfare", "pen_welfare", "ice_labor", "pen_hr",
  "goegn_help", "gne_biz", "sen_welfare", "jje_hr", "pen_job", "gne_job",
]);

export function isActiveSource(source?: string | null): boolean {
  return ACTIVE_SOURCES.has((source ?? "").trim());
}

/** 수집 상태 행 중 지금 수집 중인 소스만 남긴다(은퇴 소스의 옛 실패 행을 거른다) */
export function activeSourceStatus<T extends { source?: string | null }>(rows: T[] | null | undefined): T[] {
  return (rows ?? []).filter((row) => isActiveSource(row?.source));
}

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
