import { Breadcrumbs, BreadcrumbItem } from "@astryxdesign/core/Breadcrumbs";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { cache } from "react";
import { Metadata } from "next";
import { notFound } from "next/navigation";
import Link from "next/link";
import AdGate from "@/components/AdGate";
import BackButton from "@/components/BackButton";
import { countReviewsByProgram } from "@/lib/community";
import { PUBLIC_REVALIDATE } from "@/lib/supabase";
import DetailPrograms, { DetailChanges, ExpiredNearby } from "@/components/DetailRelated";
import { findPostBySlug, findProgramForDetail, isExpired, listSitemapPrograms } from "@/lib/db";
import { normalizeSido } from "@/lib/regions";
import { CATEGORY_COLORS, categoryLabel } from "@/lib/constants";
import { SITE_NAME, SITE_URL, categoryPageByCategory, cleanSummary, metaDescription, plainText, tidyTitle } from "@/lib/site";
import { agencyLabel, contactText, sourceLabel } from "@/lib/program-contact";
import { programDescription, programTitle } from "@/lib/seo";
import { parseGuide, displayAmountText, guideHeadline, type ProgramGuide } from "@/lib/program-guide";
import { jobPostingJsonLd } from "@/lib/job-posting";
import ProgramGuideSections, { GuideQuick } from "@/components/ProgramGuideSections";
import PracticeCheckpoint from "@/components/PracticeCheckpoint";
import TrackedLink from "@/components/TrackedLink";
import CommunityProgramReviews from "@/components/CommunityProgramReviews";
import FieldTips from "@/components/FieldTips";
import { listProgramReviews } from "@/lib/reviews";
import BookmarkButton from "@/components/BookmarkButton";
import ShareButtons from "@/components/ShareButtons";
import AddToCalendar from "@/components/AddToCalendar";
import CompareLinks from "@/components/CompareLinks";
import { deadlineDisplay, deadlineEnd, isPastEndFor, kstDate, latestIso } from "@/lib/deadline";
import { cleanAttachmentBody, isAttachmentDump } from "@/lib/attachment-body";
import { downloadPath } from "@/lib/form-download";
import { docKind, periodLabel, periodValue } from "@/lib/doc-type";
import TrustBox from "@/components/TrustBox";
import { applyMode, extractApplyUrl, linkifyHtml, type ApplyMode } from "@/lib/apply";
import { resolveDetailBlocks, type DetailBlocks, type DetailSource } from "@/lib/detail-blocks";
import DocChecklist from "@/components/DocChecklist";
import RelatedForms from "@/components/RelatedForms";
import PitfallsBlock from "@/components/PitfallsBlock";
import YearChangesBlock from "@/components/YearChangesBlock";
import FloatingNav from "@/components/FloatingNav";

// 배포 때 만든 HTML 을 그대로 보낸다 — 시간 갱신(ISR) 없음.
// 2026-11-25 이전에는 300초, 그 뒤로는 1800초 ISR 이었는데, 캐시가 지난 뒤의 재생성이 Workers 무료
// 플랜 CPU 10ms 안에서 끝나지 못해 요청 간 프로미스가 남고 그 화면이 간헐 500 이 됐다(2026-12-03).
// 공고 데이터는 하루 한 번(수집) 갱신되고 재배포에서 새로 그려지므로 지연은 배포 주기만큼이다.
// 경위·되돌리는 법: docs/isr-cache.md
export const revalidate = false;

/**
 * 빌드할 때 공개 글의 페이지를 **미리 다 그려** R2 ISR 캐시에 넣어 둔다.
 *
 * 2026-11-25 이전에는 빈 배열이라, 배포 뒤 각 상세 주소의 첫 요청이 그 자리에서 서버 렌더를 했다.
 * 그 렌더(본문 HTML 가공 + React 렌더)가 Workers 무료 플랜 CPU 10ms 를 넘겨 간헐 503(1102)/500 이 났다
 * (미국 엣지에서 142개 중 73건 실패). 만들어 둔 페이지는 캐시에서 바로 나가서 렌더를 하지 않는다.
 * 배포에 없는 새 글은 dynamicParams(기본 true)로 첫 요청 때 그리고, 이후 revalidate 로 갱신된다.
 */
export async function generateStaticParams() {
  // 빌드 때 DB 를 못 읽어도 배포는 되어야 한다 — 그때는 지금처럼 첫 요청이 그린다
  const rows = await listSitemapPrograms().catch(() => []);
  return rows.filter((p) => !!p.slug).slice(0, 400).map((p) => ({ slug: p.slug }));
}

/** 옛 크롤링 본문HTML에서 실제 내용(div.content)만 추출 후 정리 */
function extractBodyContent(html: string): string {
  const match = html.match(/<div[^>]*class=["']content["'][^>]*>([\s\S]*?)<\/div>\s*(?:<!--|<input)/);
  const raw = match ? match[1].trim() : html;
  return raw
    .replace(/\t+/g, "")
    .replace(/(<br\s*\/?>[\s\n\r]*){2,}/gi, "</p><p>")
    .replace(/^/, "<p>")
    .replace(/$/, "</p>")
    .trim();
}

/**
 * MCP 2차 가공 content_html 정리
 * - 맨 위 요약 섹션은 페이지 상단 리드 문장으로 따로 보여주므로 제거
 * - h3 → h2 (페이지 h1 아래 위계)
 * - "신청은 이렇게" 앞에서 둘로 나눠 그 사이에 본문 광고를 둔다 (그 섹션이 없으면 본문 끝에)
 */
function splitRefinedHtml(html: string, hasContact = false): [string, string] {
  let cleaned = html
    .replace(/<section class="program-summary">[\s\S]*?<\/section>\s*/i, "")
    .replace(/<h3>/g, "<h2>")
    .replace(/<\/h3>/g, "</h2>")
    // 바로가기(목차)가 가리킬 자리
    .replace(/<h2>(\s*이런 분이)/, '<h2 id="who">$1')
    .replace(/<h2>(\s*이만큼)/, '<h2 id="amount">$1')
    .replace(/<h2>(\s*신청은)/, '<h2 id="apply">$1');
  // 문의처는 제목 카드(휴대폰)와 오른쪽 카드(넓은 화면)에 이미 있다 — 본문에서 한 번 더 보여주지 않는다
  if (hasContact) cleaned = cleaned.replace(/<h2>\s*궁금한 점은 여기로\s*<\/h2>\s*<p>[\s\S]*?<\/p>\s*/, "");
  const idx = cleaned.search(/<h2[^>]*>\s*신청은/);
  if (idx <= 0) return [cleaned, ""];
  return [cleaned.slice(0, idx), cleaned.slice(idx)];
}

interface PostData {
  /** programs.id — 찜하기용 (blog_posts 는 없음) */
  id?: string;
  제목: string;
  슬러그: string;
  카테고리: string;
  요약?: string;
  지원금액?: string;
  지원대상?: string;
  신청방법?: string;
  마감일?: string;
  /** programs.apply_end — D-day 계산용 */
  신청마감일?: string;
  /** 공고 원문(출처 사이트) 주소 */
  공식URL?: string;
  /** 원문에 적힌 실제 신청 페이지 주소 — 있으면 신청 버튼은 여기로, 공고 원문은 보조 버튼 */
  신청URL?: string;
  신청방식: ApplyMode;
  메타설명?: string;
  본문_HTML?: string | null;
  가공본문: boolean; // MCP 2차 가공 HTML 여부
  발행일?: string;
  확인일?: string;
  /** 구조화 데이터(dateModified)용 원래 시각 — ISO */
  확인시각?: string;
  시도?: string;
  시군구?: string;
  출처?: string;
  /** 수집 소스 코드(pen_job·gne_job …) — 채용 게시판 판별에 쓴다 (화면에 그대로 보이지 않는다) */
  출처코드?: string;
  /** 출처 공고 번호(programs.source_id) — 채용 구조화 데이터 identifier (2026-12-17) */
  원문ID?: string;
  /** 2차 가공 한 줄 요약 제목(guide.headline) — 원문 공문 제목보다 먼저 보여 준다 (2026-12-17) */
  요약제목?: string;
  담당?: string;
  문의?: string;
  /** 상세 해설 — 체크리스트·서류·실수·비교·FAQ (lib/program-guide.ts) */
  해설?: ProgramGuide | null;
  /** 출처의 지원 유형 — 제목 꼬리말(금액/내용) 판단 */
  지원유형?: string;
  /** 자가진단·서류·함정·기준 변경의 재료 (programs row — 없으면 guide 로만 대체) */
  상세?: DetailSource;
  /** 마감 정리가 내린 글(status='expired') — 목록에는 없고 주소로만 들어올 수 있다. "마감" 안내를 띄운다 */
  마감?: boolean;
}

// generateMetadata 와 페이지 본문이 같은 요청에서 두 번 부른다 — cache 로 한 번만 읽고 한 번만 가공한다.
// (guide JSON 파싱·정리가 큰 글에서는 이 중복이 그대로 CPU 로 잡혔다)
const getPost = cache(async (rawSlug: string): Promise<{ data: PostData; source: string } | null> => {
  const slug = decodeURIComponent(rawSlug);

  // 1순위: blog_posts
  try {
    const post = await findPostBySlug(slug);
    if (post) {
      return {
        data: {
          제목: post.title ?? "",
          슬러그: post.slug ?? slug,
          카테고리: post.category ?? "",
          지원금액: post.amount ?? undefined,
          지원대상: post.target ?? undefined,
          공식URL: post.url ?? undefined,
          신청방식: "unknown",
          메타설명: post.meta_description ?? undefined,
          본문_HTML: post.content_html ?? null,
          가공본문: false,
          발행일: post.published_at ?? undefined,
        },
        source: "post",
      };
    }
  } catch (err) {
    console.error("[getPost] blog_posts 조회 실패:", err);
  }

  // 2순위: programs
  try {
    // 마감으로 내려간 글도 읽는다 — 주소는 살아 있고 "신청 기간이 지난 자료" 안내를 보여 준다 (유예 30일 뒤엔 행이 없어 404)
    const program = await findProgramForDetail(slug);
    if (!program) return null;
    const refined = !!program.summary || /program-summary/.test(program.content_html ?? "");
    const checkedAtIso = latestIso(program.refined_at, program.collected_at);
    return {
      data: {
        id: program.id,
        제목: tidyTitle(program.name ?? ""),
        슬러그: program.slug ?? slug,
        카테고리: program.category ?? "",
        요약: program.summary ?? undefined,
        지원금액: displayAmountText(program.amount),
        지원대상: program.target ?? undefined,
        신청방법: program.apply_method ?? undefined,
        마감일: program.deadline ?? undefined,
        신청마감일: program.apply_end ?? undefined,
        공식URL: program.url ?? undefined,
        신청URL: extractApplyUrl(program.apply_method, program.url) ?? undefined,
        신청방식: applyMode(program.apply_method),
        시도: program.region ?? undefined,
        시군구: program.district ?? undefined,
        메타설명: program.summary ?? undefined,
        본문_HTML: program.content_html
          ? refined ? program.content_html : extractBodyContent(program.content_html)
          : null,
        가공본문: refined,
        발행일: program.created_at ?? undefined,
        // 화면에는 한국 날짜로 (UTC 앞 10자를 그대로 쓰면 06:40 KST 수집분이 전날로 보인다, 2026-12-07)
        // 본문이 그대로라 upsert 가 'unchanged' 로 빠진 글은 collected_at 이 멈춰 있어, 다시 가공한
        // 날짜(refined_at)를 함께 보고 늦은 쪽을 쓴다 — 2026-12-09: 오늘 재작성한 글이 12-01 로 남았다.
        확인일: kstDate(checkedAtIso) ?? kstDate(program.source_updated_at) ?? undefined,
        // JSON-LD dateModified 는 원래 시각(UTC ISO)을 쓴다
        확인시각: checkedAtIso ?? program.source_updated_at ?? undefined,
        출처: sourceLabel(program.source),
        출처코드: program.source ?? undefined,
        원문ID: program.source_id ?? undefined,
        요약제목: guideHeadline(program.guide) || undefined,
        // "주택토지과" 처럼 부서만 보이지 않게 상위 기관을 앞에 붙인다 (구조화 데이터 provider 에도 그대로 쓴다)
        담당: agencyLabel(program.provider_name, program.managing_agency),
        문의: program.contact ?? undefined,
        해설: parseGuide(program.guide),
        지원유형: program.benefit_type ?? undefined,
        // migration 022 컬럼 + elig_* — 상세 페이지 위젯의 1순위 재료 (없으면 guide·target 으로 대체)
        상세: program,
        // 마감 여부는 상태값과 날짜를 함께 본다 — 마감 정리가 하루 늦어도 지난 공고를 새 공고처럼 보이지 않게
        // 2026-12-31: 자료형(지침·서식)의 deadline 은 신청 마감이 아니라 청구·신청 마감 — isPastEndFor 가 행 단위로 거른다
        마감: isExpired(program.status) || isPastEndFor(program),
      },
      source: "program",
    };
  } catch (err) {
    console.error("[getPost] programs 조회 실패:", err);
    return null;
  }
});

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  const result = await getPost(slug);
  if (!result) return { title: "페이지를 찾을 수 없어요" };
  const { data, source } = result;
  const description = postDescription(data);
  const pageUrl = `${SITE_URL}/post/${encodeURIComponent(data.슬러그)}`;
  // 한 줄 요약 제목(guide.headline)이 있으면 원문 공문 제목(70~98자) 대신 그것을 먼저 쓴다 (2026-12-17)
  const displayTitle = data.요약제목 || data.제목;
  // 레이아웃 template 이 "| 교원모아" 를 붙인다. 규칙은 lib/seo.ts
  const baseTitle = source === "program" ? programTitle(displayTitle, data.확인일, data.지원유형, data.해설?.docType) : displayTitle;
  // 마감으로 내려간 글은 제목에도 표시한다 — 검색 결과에서 지난 공고를 새 공고로 오해하지 않게
  const title = data.마감 ? `(마감) ${baseTitle}` : baseTitle;
  return {
    title,
    description,
    openGraph: {
      title,
      description,
      type: "article",
      url: pageUrl,
      siteName: SITE_NAME,
      locale: "ko_KR",
      // 모든 글이 기본 이미지 — 글마다 그리던 /og 는 Worker 번들(약 750KB)이 커서 뺐다 (2026-11-25)
      images: [{ url: `${SITE_URL}/og-default.png`, width: 1200, height: 630, alt: displayTitle }],
    },
    twitter: { card: "summary_large_image", title, description },
    alternates: { canonical: pageUrl },
    // 마감으로 내려간 글 — 링크로는 열리지만 검색 결과에 지난 공고를 남기지 않는다 (유예 30일 뒤엔 404)
    ...(data.마감 && { robots: { index: false, follow: true } }),
  };
}

/** 검색 결과 설명 — 120~150자 완결 문장 (lib/seo.ts) */
function postDescription(post: PostData): string {
  const displayTitle = post.요약제목 || post.제목;
  return (
    programDescription({
      name: displayTitle,
      // 제목을 되풀이하는 요약은 빈 문자열 — 검색 결과 설명이 같은 말을 두 번 하지 않게(2026-12-12)
      summary: cleanSummary(post.요약, displayTitle) || post.메타설명,
      category: post.카테고리,
      region: post.시도,
      district: post.시군구,
      amount: post.지원금액,
      deadline: post.마감일,
    }) || metaDescription(post.메타설명 || post.지원대상)
  );
}

/** 검색·AI 검색용 구조화 데이터 */
function jsonLd(post: PostData, source: string) {
  const pageUrl = `${SITE_URL}/post/${encodeURIComponent(post.슬러그)}`;
  const displayTitle = post.요약제목 || post.제목;
  const area = [post.시도, post.시군구].filter((v) => v && v !== "전국").join(" ") || "대한민국";
  const catPage = categoryPageByCategory(post.카테고리);
  const graph: Record<string, unknown>[] = [
    {
      "@type": source === "post" ? "Article" : "GovernmentService",
      "@id": `${pageUrl}#service`,
      name: displayTitle,
      description: postDescription(post),
      url: pageUrl,
      ...(post.카테고리 && { serviceType: `${post.카테고리} 지원` }),
      areaServed: { "@type": "AdministrativeArea", name: area },
      ...(post.담당 && { provider: { "@type": "GovernmentOrganization", name: post.담당 } }),
      ...(post.지원대상 && { audience: { "@type": "Audience", audienceType: plainText(post.지원대상).slice(0, 300) } }),
      ...((post.신청URL || post.공식URL) && {
        availableChannel: { "@type": "ServiceChannel", serviceUrl: post.신청URL || post.공식URL, name: post.신청URL ? "신청 페이지" : "공식 안내 페이지" },
      }),
      // 신청 마감 — AI·검색이 본문을 읽지 않고도 "언제까지"를 알 수 있게 (2026-12-07)
      ...(() => {
        const end = deadlineEnd(post.신청마감일, post.마감일);
        return end ? { validThrough: end } : {};
      })(),
      ...(post.발행일 && { datePublished: post.발행일 }),
      ...((post.확인시각 || post.확인일) && { dateModified: post.확인시각 || post.확인일 }),
    },
    {
      "@type": "BreadcrumbList",
      itemListElement: [
        { "@type": "ListItem", position: 1, name: "홈", item: SITE_URL },
        ...(catPage
          ? [{ "@type": "ListItem", position: 2, name: catPage.label, item: `${SITE_URL}/category/${catPage.slug}` }]
          : []),
        { "@type": "ListItem", position: catPage ? 3 : 2, name: displayTitle, item: pageUrl },
      ],
    },
  ];

  // 자주 묻는 질문 — 화면에 실제로 보이는 해설 FAQ(ProgramGuideSections)만 마크업한다.
  // 원문 필드로 자동 생성하던 FAQ 는 화면에 없어 구글 가이드(보이는 내용과 일치)에 어긋나 뺐다.
  const faq = post.해설?.faq ?? [];
  if (faq.length >= 2) {
    graph.push({
      "@type": "FAQPage",
      mainEntity: faq.map((f) => ({ "@type": "Question", name: f.q, acceptedAnswer: { "@type": "Answer", text: f.a } })),
    });
  }

  // 기간제·공무직 채용 공고 — 채용 검색·AI 답변이 "무엇을 언제까지" 뽑을 수 있게 (2026-12-08).
  // 마감이 지난 글·자료형 지침·기간을 못 읽은 글은 넣지 않는다(lib/job-posting.ts)
  const job = jobPostingJsonLd({
    title: post.제목,
    // 요약 제목(guide.headline)을 먼저 — 원문 공문 제목 98자 대신 읽기 쉬운 채용 제목을 보여 준다 (2026-12-17)
    headline: post.요약제목,
    sourceId: post.원문ID,
    docType: post.해설?.docType,
    region: post.시도,
    district: post.시군구,
    organization: post.담당 || post.출처,
    // 제목에 채용 학교가 없을 때 본문에서 찾는다 — 고용주를 교육청으로만 내보내지 않게 (2026-12-12)
    body: post.본문_HTML,
    description: postDescription(post),
    // 해설·첨부 발췌(실무 체크포인트·FAQ·'한눈에 보기')의 고용형태 단서 — 본문에 없어도 읽는다 (2026-12-23)
    guide: post.해설,
    validThrough: deadlineEnd(post.신청마감일, post.마감일),
    datePosted: post.발행일,
    url: pageUrl,
    // 채용 게시판(pen_job·gne_job) 글은 직종만 적은 제목도 채용 공고로 본다 (2026-12-11)
    sourceCode: post.출처코드,
    // 급여·고용형태·근무시간 — 페이지 '얼마'·'누가' 칸에 보이는 문장에서만 읽는다 (2026-12-15)
    amount: post.지원금액,
    target: post.지원대상,
  });
  if (job) graph.push(job);
  return { "@context": "https://schema.org", "@graph": graph };
}

export default async function PostPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const result = await getPost(slug);
  if (!result) notFound();

  const { data: post, source } = result;
  const displayTitle = post.요약제목 || post.제목;
  const color = CATEGORY_COLORS[post.카테고리] || "#64748b";
  // 하단의 "같은 지역"·"이런 지원사업도" 카드와 원문 변경 이력, 실무 팁 글 목록은
  // 브라우저가 /api/post/related · /api/community/posts 로 받아 그린다 (DetailPrograms · DetailChanges).
  // 서버는 제목 위 "실무 팁 N" 배지에 쓸 개수만 가볍게 센다 — 조회 수를 10번대에서 3번으로 줄였다.
  // 이 개수는 게시판 글이라 기본이 5분 캐시(REVIEW_REVALIDATE)지만, 여기서 그 값을 쓰면 아래 revalidate=1800
  // 페이지 캐시가 fetch TTL 쪽(5분)으로 깎인다. 상세 본문은 PUBLIC_REVALIDATE 로 센다 —
  // 배지 숫자가 최대 30분 낡는 것보다 상세 30분 캐시가 풀리는 쪽이 훨씬 비싸다.
  const programId = post.id;
  // 현장 후기·신청 팁 — 파이프라인이 공개 글을 읽고 다시 쓴 팁(pipeline/reviews.py → 003).
  // 003 이전 DB 면 빈 배열이라 섹션이 뜨지 않는다.
  const fieldTips = programId ? await listProgramReviews(programId).catch(() => []) : [];
  const reviewTotal = (programId
    ? await countReviewsByProgram([programId], { revalidate: PUBLIC_REVALIDATE })
        .then((m) => m[programId] ?? 0)
        .catch(() => 0)
    : 0) + fieldTips.length;
  // 지역 표기 → 교육청 허브 링크
  const sidoKey = post.시도 ? normalizeSido(post.시도) : null; // 약칭 = URL 키 (lib/regions.ts)
  const regionHref = !sidoKey || sidoKey === "전국" ? null : `/region/${encodeURIComponent(sidoKey)}`;
  const catPage = categoryPageByCategory(post.카테고리);
  // 자가진단·서류 체크리스트·함정·전년 대비 기준 — DB 컬럼 → guide → 원문 순으로 채운다 (lib/detail-blocks.ts)
  const detail: DetailBlocks = resolveDetailBlocks(post.상세 ?? {}, post.해설);
  const region = [post.시도, post.시군구].filter(Boolean).join(" ");
  // 제목 카드·옆 칸의 기간 표시 — 자료형은 '적용 기간', 지침에 적힌 '청구 마감'이 있으면 그것을 보여 준다
  // (lib/doc-type.ts periodValue: "상시 신청 가능" 으로 뭉개지 않게 — 2026-12-05)
  const g = post.해설;
  // 글 유형 — 가공 결과(guide.doc_type)가 없던 옛 글도 제목으로 판정해 같은 문구를 쓴다
  const docType = docKind(post.제목, g?.docType);
  // 2026-12-31: 자료형(지침·서식)의 deadline 은 신청 종료일이 아니라 '청구·신청 마감'이다 — 남은 날(D-day)·'마감됨' 은
  //   신청 종료일(apply_end)만 보고 센다. 청구 마감일은 periodValue 가 guide.deadline 의 '청구 마감' 문구로 보여 준다
  //   (서울·충북·제주 맞춤형복지 지침 3건 — deadline 2026-12-02·12-15 가 '마감됨' 으로 남지 않게).
  // "2026-10-02 ~ 2026-11-20" → "10월 2일 ~ 11월 20일 · D-13" (lib/deadline.ts)
  const dl = deadlineDisplay(docType === "notice" ? post.마감일 : null, post.신청마감일);
  // 캘린더에 저장할 마감일 — 자료형의 청구 마감은 넣지 않는다(신청 종료일만). 날짜를 못 읽는 상시·기간 미상이면 null 이라 버튼을 두지 않는다
  const calendarDay = deadlineEnd(post.신청마감일, docType === "notice" ? post.마감일 : null);
  const dday = dl.days === null ? null : dl.dday;
  const period = periodValue(post.제목, dl.text, { kind: docType, deadline: g?.deadline });
  const deadline = dday ? `${period} · ${dl.dday}` : period;
  // 본문 속 맨글자 주소(gwwell.kr/…, 네이버 단축 주소)는 눌리게
  const [bodyA, bodyB] = post.가공본문 && post.본문_HTML ? splitRefinedHtml(post.본문_HTML, !!post.문의).map(linkifyHtml) as [string, string] : ["", ""];
  // 첨부 글자를 문단 나눔 없이 올린 옛 본문(한 문단 800자↑·목차 점선·쪽번호·파일명 머리)은 펼치지 않는다.
  // 해설 칸(한눈에 보기·절차·체크리스트·서류·함정)과 접어 둔 원문 발췌가 그 자리를 맡는다 (2026-12-05).
  const dumpBody = isAttachmentDump(post.본문_HTML);
  const showBody = !!post.본문_HTML && !dumpBody;
  // 옛 덤프는 화면에서 다시 정리해 보여 준다 — 파일명·목차·쪽번호를 걷어내고 제목/불릿/문단으로,
  // 1,500자에서 문장 경계로 끊는다(새 본문은 파이프라인이 같은 규칙으로 만든다).
  const cleanedDumpHtml = dumpBody && post.본문_HTML ? cleanAttachmentBody(post.본문_HTML) : "";
  const legacyHtml = !post.가공본문 && showBody && post.본문_HTML ? linkifyHtml(post.본문_HTML) : null;

  // 신청 버튼 — 방문 전용인데 "공식 사이트에서 신청하기" 라고 쓰면 눌러도 공고문만 나온다
  // 마감된 글은 신청 페이지 대신 공고 원문으로 보낸다 (신청 페이지는 이미 닫혔거나 오류 화면이다)
  const primaryHref = (post.마감 ? post.공식URL : post.신청URL || post.공식URL) || null;
  const cta = ((): { lead: string; label: string } => {
    if (post.마감) return { lead: "신청 기간이 끝나 지금은 접수하지 않는 사업이에요. 새 자료가 올라오면 목록에서 확인하실 수 있어요.", label: "공고 원문 보기 →" };
    if (post.신청URL) return { lead: "원문에 적힌 신청 페이지로 바로 갈 수 있어요.", label: "신청 페이지로 가기 →" };
    switch (post.신청방식) {
      case "visit": return { lead: "이 자료는 방문·공문으로 진행돼요. 접수처와 서류는 아래 원문에서 확인하세요.", label: "공고 원문 보기 →" };
      case "mixed": return { lead: "온라인으로도, 직접 방문해서도 신청할 수 있어요.", label: "공식 사이트에서 신청하기 →" };
      case "online": return { lead: "신청은 공식 사이트에서 할 수 있어요.", label: "공식 사이트에서 신청하기 →" };
      default: return { lead: "자세한 신청 방법은 공고 원문에서 확인할 수 있어요.", label: "공고 원문 보기 →" };
    }
  })();

  // 제목 카드·옆 칸은 밖으로 내보내지 않고 본문의 신청 안내로 내린다 — 외부 신청 버튼은 본문 끝과 휴대폰 하단 바뿐
  const applyAnchor = bodyB ? "#apply" : "#apply-cta";
  // 자료형·서식형은 신청 공고가 아니다 — 상단 버튼도 '신청 방법'이 아니라 원문·기준으로 간다 (2026-12-25)
  const applyLabel = docType === "material" || docType === "form" ? "원문·기준 보기 ↓" : "신청 방법 보기 ↓";

  // 이 글에 실제로 있는 섹션만 — 실무 체크포인트는 목차 두 번째(한눈에 보기 다음)에 둔다
  const toc = [
    post.가공본문 && /이런 분이/.test(bodyA) && { id: "who", label: "대상" },
    post.가공본문 && /이만큼/.test(bodyA) && { id: "amount", label: "금액" },
    g?.practice && { id: "practice", label: "실무 절차" },
    bodyB && { id: "apply", label: "신청 방법" },
    g?.checklist && g.checklist.length >= 2 && { id: "check", label: "자격 확인" },
    detail.docs.length > 0 && { id: "doccheck", label: "서류" },
    detail.pitfalls.length > 0 && { id: "pitfalls", label: "함정" },
    detail.yearChanges.length > 0 && { id: "year-changes", label: "바뀐 기준" },
    g?.faq && { id: "faq", label: "자주 묻는 질문" },
    reviewTotal > 0 && { id: "community", label: "실무 팁" },
  ].filter(Boolean) as { id: string; label: string }[];

  const facts: { label: string; value: string; strong?: boolean }[] = [
    // 2차 가공 본문에는 '이만큼 받아요' 섹션이 같은 내용을 담고 있어 카드로 한 번 더 보여주지 않는다
    !post.가공본문 && post.지원금액 && { label: "지원 내용", value: plainText(post.지원금액), strong: true },
    // 지침·운영계획은 '신청 기간'이 아니라 '적용 기간' — 전부 "일정 확인 필요"로 비어 보이던 자리 (lib/doc-type.ts)
    { label: periodLabel(post.제목, docType), value: period }, // D-day 는 바로 위 배지에 있다
    region && { label: "지역", value: region },
    // 문의처가 부서 이름까지 담고 있으면 담당 칸은 같은 말의 반복이다
    post.담당 && !post.문의 && { label: "담당", value: post.담당 },
    post.문의 && { label: "문의", value: contactText(post.문의) }, // 휴대폰에서는 오른쪽 카드가 숨겨져 여기서만 보인다
  ].filter(Boolean) as { label: string; value: string; strong?: boolean }[];

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd(post, source)) }} />
      <FloatingNav />
      <div className="max-w-5xl mx-auto px-4 py-8">
        <BackButton />

        {/* 경로 */}
        <div className="mt-3">
          <Breadcrumbs label="현재 위치" separator="›" variant="supporting">
          <BreadcrumbItem href="/">홈</BreadcrumbItem>
          {post.카테고리 && (
            <>
<BreadcrumbItem href={catPage ? `/category/${catPage.slug}` : `/?cat=${encodeURIComponent(post.카테고리)}&all=1`}>{categoryLabel(post.카테고리)}</BreadcrumbItem>
            </>
          )}
        </Breadcrumbs>
        </div>

        <div className="flex flex-col lg:flex-row gap-6 mt-4">
          {/* ── 본문 ── */}
          <article className="flex-1 min-w-0 space-y-4">
            {/* 마감 정리가 내린 글(소프트 딜리트) — 목록·검색에서는 빠졌고 주소로만 들어온 사람에게 이유와 대안을 준다 */}
            {post.마감 && (
              <Banner
                status="warning"
                title="신청 기간이 지난 자료입니다"
                description={
                  <>
                    <span className="block">
                      신청 기간이 끝나 목록과 검색에서 내려갔어요. 내용은 참고용으로 남겨 두었으니,
                      지금 볼 수 있는 비슷한 자료는 아래 ‘이런 자료도 있어요’에서 확인해 보세요.
                    </span>
                    {deadline && <span className="mt-1.5 block">신청 기간: {deadline}</span>}
                  </>
                }
              />
            )}
            {/* 마감 안내 바로 밑 — 지금 볼 수 있는 비슷한 자료 3건 (상세 하단과 같은 점수식) */}
            {post.마감 && (
              <ExpiredNearby
                slug={post.슬러그}
                category={post.카테고리}
                region={post.시도}
                district={post.시군구}
                title={post.제목}
              />
            )}
            <header id="post-header"><Card elevation="low" padding={6}>
              <div className="flex flex-wrap items-center gap-2 mb-3">
                {dday && (
                  <Badge variant={!dl.closed && dl.days !== null && dl.days <= 7 ? "error" : "neutral"} label={dday} />
                )}
                {post.카테고리 && (
                  <Badge label={categoryLabel(post.카테고리)} style={{ backgroundColor: `${color}15`, color, border: `1px solid ${color}30` }} />
                )}
                {/* 회원이 남긴 실무 팁이 쌓였으면 제목 바로 위에서 보여 준다 — 눌러서 아래 칸으로 내려간다 */}
                {reviewTotal > 0 && (
                  <a href="#community" className="hover:brightness-95" aria-label={`실무 팁 ${reviewTotal}건 — 실무 팁 칸으로 이동`}>
                    <Badge variant="info" label={`실무 팁 ${reviewTotal}`} />
                  </a>
                )}
                {region && (regionHref ? (
                  <Link href={regionHref} className="text-xs text-[var(--text-subtle)] underline-offset-2 hover:text-[var(--accent-dark)] hover:underline">
                    {region} 교육청 자료 보기 →
                  </Link>
                ) : (
                  <span className="text-xs text-[var(--text-subtle)]">{region}</span>
                ))}
              </div>
              <Heading level={1}>
                {displayTitle}
              </Heading>
              {cleanSummary(post.요약, post.제목) && (
                <p className="mt-3 text-base sm:text-lg leading-relaxed text-[var(--text-muted)]">{cleanSummary(post.요약, post.제목)}</p>
              )}

              {/* 핵심 요약 — 한눈에 보는 정보 */}
              {/* 카드 안에 카드를 또 넣지 않는다 — 이름·값을 한 줄씩, 선으로만 나눈다 */}
              <dl className="mt-5 divide-y divide-[var(--border)] border-y border-[var(--border)]">
                {facts.map((f) => (
                  <div key={f.label} className="flex gap-4 py-2.5">
                    <dt className="w-16 shrink-0 text-[14px] text-[var(--text-subtle)] pt-px">{f.label}</dt>
                    <dd className={`min-w-0 text-sm leading-relaxed ${f.strong ? "font-semibold" : "text-[var(--text)]"}`} style={f.strong ? { color } : undefined}>
                      <span className="line-clamp-3">{f.value}</span>
                    </dd>
                  </div>
                ))}
              </dl>

              {(post.출처 || post.확인일) && (
                <p className="mt-4 text-xs text-[var(--text-subtle)]">
                  {post.출처 && <>출처: {post.출처}</>}
                  {post.출처 && post.확인일 && " · "}
                  {post.확인일 && <>정보 확인일: {post.확인일}</>}
                </p>
              )}

              {/* 원문·신청으로 나가는 외부 버튼은 첫 화면에 두지 않는다 — 본문·해설·서류·관련 공고를
                  다 읽은 글 맨 끝(id="apply-cta")에만 둔다. 2026-12-04에는 원문이 3,200px 아래에만
                  있어서 첫 화면에도 같은 버튼을 두었는데(place: header), 첫 화면에서 바로 외부로 빠져
                  나간다는 지적을 받아 2026-12-08 걷었다. 상단에는 내부 이동(신청 방법 보기 ↓)만 둔다. */}
              {/* 공유 + 휴대폰 신청·찜 (넓은 화면은 오른쪽 카드가 맡는다) */}
              <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <ShareButtons title={post.제목} text={cleanSummary(post.요약, post.제목) || undefined} url={`${SITE_URL}/post/${encodeURIComponent(post.슬러그)}`} slug={post.슬러그} />
                {(primaryHref || post.id) && (
                  <div className="flex items-center gap-2 lg:hidden">
                    {post.id && <BookmarkButton programId={post.id} name={post.제목} size="sm" />}
                    {primaryHref && (
                      <Button label={applyLabel} href={applyAnchor} />
                    )}
                  </div>
                )}
              </div>

              {/* 마감일 저장 — 서버에 파일을 만들지 않고 브라우저에서만 .ics 를 만든다(정적 캐시 유지) */}
              {!post.마감 && calendarDay && (
                <div className="mt-4">
                  <AddToCalendar
                    title={post.제목}
                    date={calendarDay}
                    deadlineText={dl.text}
                    url={`${SITE_URL}/post/${encodeURIComponent(post.슬러그)}`}
                    siteName={SITE_NAME}
                  />
                </div>
              )}
            </Card></header>

            {/* 이 자료를 읽은 사람이 바로 계산·비교로 이어지게 — 분야별 계산기·비교 글 */}
            <CompareLinks category={post.카테고리} />

            {post.해설?.quick && <GuideQuick quick={post.해설.quick} color={color} docType={docType} />}

            {/* 실무 체크포인트 — 결재선·단계·서류·시기. 한눈에 보기 바로 아래(첫 화면 안)에 둔다 */}
            {post.해설?.practice && (
              <PracticeCheckpoint practice={post.해설.practice} color={color} source={post.출처} />
            )}

            {/* 바로가기 — 휴대폰에서 9,000px 넘는 글이라 실무 팁·FAQ 까지 한 번에 내려갈 길을 준다 */}
            {toc.length >= 3 && (
              <nav aria-label="이 글에서 바로가기" className="flex flex-wrap gap-2">
                {toc.map((t) => (
                  <Button key={t.id} href={`#${t.id}`} label={t.label} size="lg" />
                ))}
              </nav>
            )}

            {/* 상단 광고 — '한눈에 보기' 를 읽은 지점. 첫 화면은 콘텐츠로 시작하므로 제목 카드 위에는 두지 않는다 */}
            <AdGate surface="in-article" slot="post-top" className="ad-banner-wrap" />

            {!post.가공본문 && !cleanSummary(post.요약, post.제목) && (
              <Banner
                status="info"
                title="교육청 원문 그대로 보여 드려요"
                description="쉬운 말 정리와 해설은 준비 중이에요. 원문 주소는 이 글 맨 끝에서 확인할 수 있어요."
              />
            )}

            {post.가공본문 && showBody ? (
              <Card elevation="low" padding={0}><div className="prose prose-lg max-w-none p-6 sm:p-8 prose-h2:text-lg prose-h2:mt-8 prose-h2:mb-3 first:prose-h2:mt-0">
                <div dangerouslySetInnerHTML={{ __html: bodyA }} />
                {/* 본문 광고 1개 — '신청은 이렇게' 섹션이 있으면 그 앞, 없으면 본문 끝 (어느 쪽이든 항상 1개) */}
                <div className="not-prose -mx-6 sm:-mx-8">
                  <AdGate surface="in-article" slot="post-mid" className="ad-banner-wrap" />
                </div>
                {bodyB && <div dangerouslySetInnerHTML={{ __html: bodyB }} />}
              </div></Card>
            ) : legacyHtml ? (
              <>
                <Card elevation="low" padding={0}>
                  <div className="prose prose-lg max-w-none p-6" dangerouslySetInnerHTML={{ __html: legacyHtml ?? "" }} />
                </Card>
                <AdGate surface="in-article" slot="post-mid" className="ad-banner-wrap" />
              </>
            ) : (
              <Card elevation="low" padding={6}><div className="space-y-5">
                {/* 본문이 첨부 덤프였던 글 — 같은 내용을 다시 펼치지 않고, 해설과 접어 둔 원문 발췌로 안내한다 */}
                {dumpBody && (
                  <section>
                    <Banner
                      status="info"
                      title="이 자료는 교육청 첨부 파일(한글·PDF)로 안내돼요"
                      description="아래는 첨부 파일(한글·PDF)에서 읽은 내용을 목차·쪽번호 없이 정리한 것이에요. 전체 문장과 서식은 첨부 파일로 확인하세요."
                    />
                    {cleanedDumpHtml ? (
                      <div
                        className="prose prose-lg mt-3 max-w-none prose-h3:text-base prose-h3:mt-5 prose-h3:mb-2 prose-p:my-2"
                        dangerouslySetInnerHTML={{ __html: cleanedDumpHtml }}
                      />
                    ) : post.해설?.attachmentExcerpt ? (
                      <details className="mt-3 rounded-[var(--r-md)] border border-[var(--border)] bg-[var(--bg-subtle)] p-4">
                        <summary className="cursor-pointer text-sm font-semibold text-[var(--text)]">원문 발췌 보기</summary>
                        <div className="mt-2 whitespace-pre-line text-[13.5px] leading-relaxed text-[var(--text-muted)]">
                          {post.해설.attachmentExcerpt}
                        </div>
                      </details>
                    ) : null}
                    {post.해설?.forms && post.해설.forms.length > 0 && (
                      <p className="mt-3 text-sm">
                        <Link
                          href={downloadPath(post.슬러그, 0)}
                          className="text-[var(--accent-dark)] underline underline-offset-2"
                        >
                          첨부 파일(서식·공고문) 받으러 가기 →
                        </Link>
                      </p>
                    )}
                  </section>
                )}
                {post.지원대상 && (
                  <section>
                    <Heading level={2} className="mb-3">
                      <span className="mr-2 w-0.5 h-4 rounded-full inline-block align-middle" style={{ backgroundColor: color }} />
                      이런 분이 받을 수 있어요
                    </Heading>
                    <Card variant="muted" padding={4}>
                      <div className="text-sm text-[var(--text-muted)] leading-relaxed whitespace-pre-line">{post.지원대상}</div>
                    </Card>
                  </section>
                )}

                <AdGate surface="in-article" slot="post-mid" className="ad-banner-wrap" />

                {post.신청방법 && (
                  <section>
                    <Heading level={2} className="mb-3">
                      <span className="mr-2 w-0.5 h-4 rounded-full inline-block align-middle" style={{ backgroundColor: color }} />
                      신청은 이렇게 해요
                    </Heading>
                    <div className="space-y-2">
                      {post.신청방법.split(/\n|(?=\d+\.)/).filter((s) => s.trim()).map((step, i) => (
                        <Card key={i} variant="muted" padding={3}><div className="flex items-start gap-3">
                          <span
                            className="flex-shrink-0 w-5 h-5 rounded-full text-white text-xs font-bold flex items-center justify-center mt-0.5"
                            style={{ backgroundColor: color }}
                          >
                            {i + 1}
                          </span>
                          <p className="text-sm text-[var(--text-muted)] leading-relaxed [&_a]:underline [&_a]:underline-offset-2" dangerouslySetInnerHTML={{ __html: linkifyHtml(plainText(step.replace(/^\d+\.\s*/, "").trim())) }} />
                        </div></Card>
                      ))}
                    </div>
                  </section>
                )}
              </div></Card>
            )}

            {/* 휴대폰: 신청 방법('신청은 이렇게 해요')을 읽은 바로 그 자리 — 넓은 화면은 오른쪽 카드에 있다.
                본문이 세 갈래(가공본문+원문 / 원문만 / 폴백)로 갈려도 어느 쪽이든 본문 끝 = 신청 방법 끝이다 */}
            {post.해설?.forms && (
              <div className="lg:hidden">
                <RelatedForms forms={post.해설.forms} slug={post.슬러그} variant="inline" />
              </div>
            )}

            {/* 해설(guide)이 아직 없는 글 — 서류·함정·기준 변경은 원문에서 뽑은 값만으로도 보여 준다 */}
            {!post.해설 && (detail.pitfalls.length > 0 || detail.docs.length > 0 || detail.yearChanges.length > 0) && (
              <div className="space-y-4">
                <PitfallsBlock pitfalls={detail.pitfalls} source={detail.pitfallsSource} color={color} />
                <YearChangesBlock changes={detail.yearChanges} color={color} />
                {detail.docs.length > 0 && <DocChecklist docs={detail.docs} slug={post.슬러그} />}
              </div>
            )}

            {post.해설 && (
              <ProgramGuideSections guide={post.해설} color={color} name={post.제목} detail={detail} slug={post.슬러그} />
            )}

            {/* 세 번째 광고 — 해설(FAQ)을 다 읽은 자리. 예전에는 글 맨 끝(휴대폰에서 82% 지점)이라 거의 보이지 않았고,
                두 번째 광고와 4,900px 떨어져 있었다. 개수는 그대로 3개, 신청 버튼과는 떨어져 있다 */}
            <AdGate surface="in-article" slot="post-bottom" className="ad-banner-wrap" />

            {/* 현장 후기·신청 팁 — 공개 글을 읽고 다시 쓴 팁. 해설(실무 절차)을 읽은 자리에서 이어진다 */}
            <FieldTips reviews={fieldTips} topic={post.카테고리} />

            {/* 회원이 직접 남긴 실무 팁 & 건의 — 공식 정보·해설을 읽은 자리에서 이어진다.
                누구나 전문을 읽는다(2026-11-30). 쓰기만 로그인 회원. */}
            {post.id && (
              <CommunityProgramReviews programId={post.id} programName={post.제목} fieldTipCount={fieldTips.length} />
            )}

            <DetailChanges
              slug={post.슬러그}
              category={post.카테고리}
              region={post.시도}
              district={post.시군구}
              programId={post.id}
              title={post.제목}
            />

            {/* 같은 지역·같은 분야 카드 — 브라우저가 /api/post/related 로 받아 그린다 (DetailRelated.tsx).
                서버 HTML 에서 빼서 ISR 재생성 CPU 를 낮췄다. 검색에 실리는 본문이 아니라 탐색용 목록이다. */}
            <DetailPrograms
              slug={post.슬러그}
              category={post.카테고리}
              region={post.시도}
              district={post.시군구}
              regionLabel={region}
              regionHref={regionHref}
              categoryHref={catPage ? `/category/${catPage.slug}` : post.카테고리 ? `/?cat=${encodeURIComponent(post.카테고리)}&all=1` : null}
              categoryLabel={post.카테고리 ? categoryLabel(post.카테고리) : undefined}
              programId={post.id}
              title={post.제목}
              color={color}
            />
            {/* 신뢰 박스 — 출처(교육청 게시판)·확인일·민간 서비스 고지·오류 신고 (2026-12-04) */}
            <TrustBox
              source={post.출처}
              agency={post.담당}
              contact={post.문의}
              checkedAt={post.확인일}
              officialUrl={post.공식URL}
            />

            {/* 원문·신청으로 나가는 유일한 외부 버튼 — 본문·해설·서류·후기·관련 공고를 모두 읽은 글 맨 끝.
                실제 신청은 원문에서 해야 하므로 버튼은 지우지 않고 자리만 내렸다 (2026-12-08). */}
            {primaryHref && (
              <Card id="apply-cta" elevation="low" padding={6} className="text-center" style={{ borderTop: `3px solid ${color}` }}>
                <p className="text-sm text-[var(--text-muted)] mb-3">{cta.lead}</p>
                {dday && <p className={`text-xs font-bold mb-3 ${dl.closed ? "text-stone-500" : "text-[var(--danger)]"}`}>{dl.text} · {dl.dday}</p>}
                <TrackedLink event="official_click" params={{ slug: post.슬러그, place: "body" }}
                  href={primaryHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  button="primary"
                >
                  {cta.label}
                </TrackedLink>
                {post.신청URL && post.공식URL && (
                  <p className="mt-3 text-xs text-[var(--text-subtle)]">
                    <a href={post.공식URL} target="_blank" rel="noopener noreferrer" className="py-3 underline underline-offset-2 hover:text-[var(--text)]">원문 보기 ↗</a>
                  </p>
                )}
                {post.id && (
                  <div className="mx-auto mt-3 max-w-[280px]">
                    <BookmarkButton programId={post.id} name={post.제목} size="lg" />
                  </div>
                )}
              </Card>
            )}

            {/* 휴대폰 하단 고정 신청 바는 2026-11-30에 걷었다 — 화면 아래를 계속 덮고 있어
                본문보다 외부 이동을 재촉하는 것처럼 보였다는 지적. 신청·원문 링크는 본문의
                '신청 방법' 버튼과 아랫칸 카드에 그대로 있다. */}
          </article>

          {/* ── 오른쪽: 마감·찜 요약 카드 (광고 없음, 외부 링크 없음) ── */}
          <aside className="lg:w-64 space-y-4 sidebar-sticky self-start hidden lg:block max-h-[calc(100vh-92px)] overflow-y-auto">
            <Card elevation="low" padding={5} style={{ borderTop: `3px solid ${color}` }}>
              <p className="text-xs text-[var(--text-subtle)] mb-1">{periodLabel(post.제목, docType)}</p>
              <p className={`text-sm font-semibold mb-4 ${dday ? (dl.closed ? "text-stone-500" : "text-[var(--danger)]") : "text-[var(--accent-dark)]"}`}>
                {deadline}
              </p>
              {post.id && <BookmarkButton programId={post.id} name={post.제목} size="lg" />}
              {primaryHref && (
                <Button label={applyLabel} variant="ghost" width="100%" href={applyAnchor} />
              )}
            </Card>
            {/* 서식·공고문 — 신청 기간 카드에 이어 두고, 어려운 말 풀이 위에 (휴대폰은 본문 흐름) */}
            {post.해설?.forms && <RelatedForms forms={post.해설.forms} slug={post.슬러그} variant="side" />}
          </aside>
        </div>
      </div>
    </div>
  );
}
