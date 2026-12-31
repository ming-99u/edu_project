import { fetchProgramStats, listProgramsForLlms, listSourceStatusForLlms } from "@/lib/db";
import { CATEGORY_PAGES, SITE_DESCRIPTION, SITE_NAME, SITE_URL, SIDO_LIST, cleanSummary } from "@/lib/site";
import { isThinListing } from "@/lib/ad-policy";
import { deadlineEnd, daysUntil, isGuideRow } from "@/lib/deadline";
import { normalizeSido } from "@/lib/regions";
import { COMPARE_PAGES } from "@/lib/compare-pages";
import { CALCULATOR_SEO } from "@/lib/calc-seo";
import { loadWelfareOffices } from "@/lib/calc-rules";
import { collectionStatusLine } from "@/lib/llms-status";

// AI 검색(ChatGPT·Claude·Perplexity 등)이 사이트 구조를 빠르게 파악하도록 하는 안내문 (llmstxt.org 형식)
export const revalidate = false; // 배포 때 만든 안내문을 그대로 (시간 갱신 없음 — docs/isr-cache.md)

export async function GET() {
  const [programs, stats, offices, sources] = await Promise.all([
    listProgramsForLlms().catch(() => []),
    fetchProgramStats().catch(() => []),
    loadWelfareOffices().catch(() => []),
    listSourceStatusForLlms().catch(() => []),
  ]);
  // 마지막 수집일·막힌 출처 한 줄 (2026-12-22) — 표가 없거나 비면 줄을 넣지 않는다
  const statusLine = collectionStatusLine(sources);
  // 지침 원문에서 확인한 교육청은 DB(edu_calc_rules) 값에 따라 달라진다 — 안내문이 옛 목록을 말하지 않게 매 배포 때 다시 센다
  const verifiedOffices = offices.filter((o) => o.verified).map((o) => o.code);
  const verifiedLabel = verifiedOffices.length ? verifiedOffices.join("·") : "서울·경기";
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
    ...(statusLine ? [statusLine] : []),
    "",
    "## 핵심 경로",
    "",
    `- [지금 신청 가능한 자료](${SITE_URL}/open): 신청 기간이 남은 자료만 마감 임박 순으로 모았습니다.`,
    `- [전체 자료](${SITE_URL}/): 교육청·분야별 검색`,
    `- [새로 올라온 자료·마감 임박](${SITE_URL}/latest): 최근 7일 새 자료와 신청 기한이 가까운 자료`,
    `- [계산기](${SITE_URL}/calculator): 맞춤형복지 점수·연가·육아시간 계산기. 아래 계산기 항목의 URL 파라미터로 조건을 담아 바로 계산할 수 있습니다.`,
    `- [비교 가이드](${SITE_URL}/compare): 시·도교육청별 복지 배점, 정규·기간제, 연가·병가를 표로 비교한 글`,
    `- [첨부 서식·공고문 안내](${SITE_URL}/post/{슬러그}/download?i={서식번호}): 파일 정보·준비 서류와 함께 안내한 뒤 교육청 원문으로 연결`,
    `- [실무 팁·공유](${SITE_URL}/community): 교직원이 남긴 행정 절차의 막힌 곳과 해결법, 건의`,
    `- [시즌 타임라인](${SITE_URL}/timeline): 신학기·방학·연말에 몰리는 복지·복무 일정`,
    "",
    "## 기계 판독 자료 (에이전트용)",
    "",
    `- [계산기 기준값 JSON](${SITE_URL}/calc-rules.json): 교육청별 맞춤형복지 배정 점수(기본·근속·가족·추가 점수, verified 여부)와 전국 공통 연가·육아시간 기준의 기계 판독 표. 숫자를 인용할 때 이 파일을 기준으로 쓰세요.`,
    // 2026-12-14: 실제로 있는 목록 API 를 안내한다. 예시는 그대로 복사해 부를 수 있게 퍼센트 인코딩으로 적는다
    // — 한글 값을 인코딩 없이 보내면 Next 가 400 으로 끊는다(`?office=경기` → 400, 0바이트).
    `- 자료 목록 JSON: ${SITE_URL}/api/programs?pageSize=100&offset=0 — records(한 장 최대 100건)와 offset(다음 장 시작 위치)을 돌려줍니다. 응답에 offset 이 없으면 마지막 장입니다. 전체 건수·분야·교육청별 건수는 ${SITE_URL}/api/stats`,
    `  - 분야·교육청으로 걸러 받을 때: ${SITE_URL}/api/programs?cat=%EA%B8%B0%EA%B0%84%EC%A0%9C%C2%B7%EA%B3%B5%EB%AC%B4%EC%A7%81&region=%EB%B6%80%EC%82%B0&pageSize=100 — cat 은 맞춤형복지·복무·휴가·수당·급여·연수·자격·기간제·공무직·제휴·생활, region 은 서울·경기·부산 등 시·도 이름`,
    `  - **한글 값은 퍼센트 인코딩해서 보내세요.** \`region=부산\`·\`cat=복무·휴가\` 처럼 날로 보내면 400(빈 응답)이 돌아옵니다`,
    `- [사이트맵](${SITE_URL}/sitemap.xml) · [RSS](${SITE_URL}/rss.xml) · [Open Hub](${SITE_URL}/open) — 지금 볼 수 있는 자료의 전체 주소와 마감·분야·지역 축`,
    "",
    "## 계산기",
    "",
    "계산은 브라우저에서만 하고 입력값을 저장하지 않습니다. 주소에 파라미터를 붙이면 같은 조건으로 열립니다.",
    "",
    `- [맞춤형복지 점수 계산기](${SITE_URL}/calculator/welfare): ${CALCULATOR_SEO.welfare.description}`,
    `  - 파라미터: \`office\`(서울·경기·인천…17개 시도), \`years\`(근속연수 0~60), \`spouse\`(1/0), \`dependents\`(직계존속 수), \`children\`(자녀 수), \`hire\`(올해 발령 월 1~12, 이전 발령은 \`before\`), \`fixed\`(기간제 1/0), \`months\`(계약 개월 1~12), \`health\`(건강검진 1/0), \`optout\`(단체보험 면제 점수)`,
    `  - 예: ${SITE_URL}/calculator/welfare?office=%EA%B2%BD%EA%B8%B0&years=12&spouse=1&children=2 — office 값은 퍼센트 인코딩(\`office=경기\` 로 보내면 400)`,
    `  - 조건이 붙은 주소는 서버가 그 조건으로 계산한 **결과(점수·계산 내역)** 를 HTML 에 담아 돌려줍니다. 같은 주소를 조건 없이 열면 기본값(서울·근속 0년) 화면이 나오니, 조건을 인용할 때는 반드시 파라미터를 붙인 주소를 쓰세요.`,
    `  - 지표: 1점 = 1,000원. ${verifiedLabel}교육청은 2026년 지침 원문 확인값, 나머지 교육청은 국가 기준 참고값(verified=false).`,
    `  - 기계 판독 표: [${SITE_URL}/calc-rules.json](${SITE_URL}/calc-rules.json) — 교육청별 기본·근속·가족 점수를 그대로 담았습니다.`,
    `- [연가 일수 계산기](${SITE_URL}/calculator/leave): ${CALCULATOR_SEO.leave.description}`,
    `  - 파라미터: \`hired\`(임용일 YYYY-MM-DD), \`kind\`(official·teacher·staff), \`used\`(사용 연가), \`weekly\`(시간선택제 주당 시간), \`similar\`·\`noabsence\`·\`nosick\`(1/0)`,
    `  - 예: ${SITE_URL}/calculator/leave?hired=2019-03-01&used=6`,
    `  - 기준표(재직기간별 일수): 1년 미만 11일 · 1~3년 15일 · 3~4년 16일 · 4~5년 17일 · 5~6년 20일 · 6년 이상 21일 (「지방공무원 복무규정」 제7조)`,
    `- [육아시간 계산기](${SITE_URL}/calculator/childcare-time): ${CALCULATOR_SEO.childcare.description}`,
    `  - 파라미터: \`birth\`(자녀 생년월일 YYYY-MM-DD), \`used\`(사용 개월 0~36), \`days\`(월 평균 근무일), \`mode\`(full·part), \`weekly\`(주당 근무시간)`,
    `  - 예: ${SITE_URL}/calculator/childcare-time?birth=2021-05-01&used=12`,
    "",
    "## 비교",
    "",
    "법령·교육청 지침 원문에서 확인한 값만 표로 정리했습니다. 확인하지 못한 칸은 '확인 필요·참고'로 표시합니다.",
    "",
    ...COMPARE_PAGES.map((page) => `- [${page.title}](${SITE_URL}/compare/${page.slug}): ${page.description}`),
    "",
    "## 첨부 서식·공고문",
    "",
    `자료의 첨부 파일은 교육청 원문 주소로 바로 보내지 않고, 안내 페이지를 한 번 거쳐 내려받습니다: ${SITE_URL}/post/{슬러그}/download?i={서식번호}`,
    "안내 페이지에는 파일 정보·형식, 함께 준비할 서류, 행정 처리 순서, 자주 놓치는 점, 같은 교육청·분야 자료가 함께 있습니다.",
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
      // 제목을 되풀이하는 요약은 빈 문자열로 걸러진다 — 그때는 분야 이름으로 대신한다(2026-12-12)
      const desc = cleanSummary(p.summary, p.name) || `${p.category ?? ""} 자료`;
      const name = p.name.replace(/\[/g, "(").replace(/\]/g, ")");
      // 마감을 줄에 병기한다 — 에이전트가 본문을 읽지 않고도 "언제까지"를 알 수 있게 (2026-12-07)
      // 2026-12-31: 자료형(지침·운영계획)의 deadline 은 '청구·신청 마감'이다 — 신청 마감과 같은 말로 쓰면
      //   지난 자료로 오해한다(서울·충북·제주 맞춤형복지 지침 3건). 신청 종료일(apply_end)만 '마감'으로 쓴다.
      const guideDoc = isGuideRow(p);
      const end = deadlineEnd(p.apply_end, guideDoc ? null : p.deadline);
      const claim = guideDoc ? deadlineEnd(null, p.deadline) : null;
      const dday = end
        ? ` · ${end} 마감${daysUntil(end) < 0 ? "(지남)" : ""}`
        : claim
          ? ` · ${claim} 청구 마감${daysUntil(claim) < 0 ? "(지남)" : ""}`
          : " · 상시·기간 확인";
      return `- [${name}](${SITE_URL}/post/${encodeURIComponent(p.slug)}): ${where}${dday} · ${desc}`;
    }),
    "",
    `사이트맵: ${SITE_URL}/sitemap.xml`,
  ];
  return new Response(lines.join("\n"), {
    headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "s-maxage=3600, stale-while-revalidate=86400" },
  });
}
