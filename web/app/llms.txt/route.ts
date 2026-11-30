import { fetchProgramStats, listProgramsForLlms } from "@/lib/db";
import { CATEGORY_PAGES, SITE_DESCRIPTION, SITE_NAME, SITE_URL, SIDO_LIST, plainText } from "@/lib/site";
import { isThinListing } from "@/lib/ad-policy";
import { normalizeSido } from "@/lib/regions";

// AI 검색(ChatGPT·Claude·Perplexity 등)이 사이트 구조를 빠르게 파악하도록 하는 안내문 (llmstxt.org 형식)
export const revalidate = 3600; // 1시간마다 새로 만듦

export async function GET() {
  const [programs, stats] = await Promise.all([
    listProgramsForLlms().catch(() => []),
    fetchProgramStats().catch(() => []),
  ]);
  const regionCounts = stats.reduce<Record<string, number>>((acc, row) => {
    const sido = row.region ? normalizeSido(row.region) : null;
    if (sido) acc[sido] = (acc[sido] ?? 0) + (Number(row.cnt) || 0);
    return acc;
  }, {});
  const lines: string[] = [
    `# ${SITE_NAME}`,
    "",
    `> ${SITE_DESCRIPTION}`,
    "",
    `${SITE_NAME}는 교육청 공식 사이트가 아니며, 각 시·도교육청이 공개한 게시판 자료를 모아 정리합니다.`,
    "자료마다 원문 주소와 첨부 지침 파일을 함께 제공하고, 대상·기간·준비서류는 원문에서 확인한 값만 표시합니다.",
    "신청·문의는 각 페이지의 교육청 원문에서 합니다.",
    `운영: 민간 개인 서비스 (소개: ${SITE_URL}/about, 문의: ${SITE_URL}/contact)`,
    "",
    "## 주요 페이지",
    "",
    `- [전체 자료](${SITE_URL}/): 교육청·분야별 검색`,
    `- [새로 올라온 자료·마감 임박](${SITE_URL}/latest): 최근 7일 새 자료와 신청 기한이 가까운 자료`,
    `- [실무 팁·공유](${SITE_URL}/community): 교직원이 남긴 행정 절차의 막힌 곳과 해결법, 건의`,
    "",
    "## 분야별",
    "",
    ...CATEGORY_PAGES.map((c) => `- [${c.label}](${SITE_URL}/category/${c.slug}): ${c.intro}`),
    "",
    "## 교육청별",
    "",
    ...SIDO_LIST.filter((s) => !isThinListing(regionCounts[s] ?? 0)).map(
      (s) => `- [${s} 교육청 자료](${SITE_URL}/region/${encodeURIComponent(s)})`
    ),
    "",
    "## 자료",
    "",
    ...programs.map((p) => {
      const where = p.region && p.region !== "전국" ? p.region : "전국 공통";
      const desc = plainText(p.summary) || `${p.category ?? ""} 자료`;
      const name = p.name.replace(/\[/g, "(").replace(/\]/g, ")");
      return `- [${name}](${SITE_URL}/post/${encodeURIComponent(p.slug)}): ${where} · ${desc}`;
    }),
    "",
    `사이트맵: ${SITE_URL}/sitemap.xml`,
  ];
  return new Response(lines.join("\n"), {
    headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "s-maxage=3600, stale-while-revalidate=86400" },
  });
}
