/**
 * 비교 페이지 본문 (/compare/[slug]).
 *
 * 글은 lib/compare-pages.ts 에 있다(순수 데이터). 이 파일은 화면·구조화 데이터만 맡는다.
 *  - 표를 서버 HTML 로 그린다 — 외부 에이전트(ClaudeBot·GPTBot)가 자바스크립트 없이 읽고 인용할 수 있게
 *  - FAQPage·BreadcrumbList·WebPage 를 붙인다 (화면에 실제로 보이는 Q&A 만 마크업)
 *  - 3편뿐이라 generateStaticParams 로 빌드 때 다 그려 둔다 (Workers CPU 절약)
 */
import { Breadcrumbs, BreadcrumbItem } from "@astryxdesign/core/Breadcrumbs";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import AdGate from "@/components/AdGate";
import WelfareScoreTable from "@/components/WelfareScoreTable";
import { loadWelfareOffices } from "@/lib/calc-rules";
import { COMPARE_PAGES, comparePageBySlug } from "@/lib/compare-pages";
import { SITE_NAME, SITE_URL } from "@/lib/site";

// 배포 때 만든 HTML 을 그대로 보낸다 — 시간 갱신(ISR) 없음(docs/isr-cache.md).
export const revalidate = false;

export function generateStaticParams() {
  return COMPARE_PAGES.map((page) => ({ slug: page.slug }));
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  const page = comparePageBySlug(slug);
  if (!page) return { title: "비교 페이지를 찾을 수 없어요" };
  const url = `${SITE_URL}/compare/${page.slug}`;
  return {
    title: page.metaTitle,
    description: page.description,
    alternates: { canonical: url },
    openGraph: { images: [{ url: `${SITE_URL}/og-default.png`, width: 1200, height: 630 }], title: page.metaTitle, description: page.description, url, siteName: SITE_NAME, locale: "ko_KR", type: "article" },
    twitter: { card: "summary_large_image", title: page.metaTitle, description: page.description },
  };
}

function jsonLd(page: ReturnType<typeof comparePageBySlug>) {
  if (!page) return null;
  const url = `${SITE_URL}/compare/${page.slug}`;
  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "WebPage",
        "@id": `${url}#page`,
        name: page.metaTitle,
        description: page.description,
        url,
        inLanguage: "ko-KR",
        dateModified: page.updated,
        isPartOf: { "@type": "WebSite", name: SITE_NAME, url: SITE_URL },
        publisher: { "@type": "Organization", name: SITE_NAME, url: SITE_URL },
      },
      {
        "@type": "BreadcrumbList",
        itemListElement: [
          { "@type": "ListItem", position: 1, name: "홈", item: SITE_URL },
          { "@type": "ListItem", position: 2, name: "비교", item: `${SITE_URL}/compare` },
          { "@type": "ListItem", position: 3, name: page.title, item: url },
        ],
      },
      ...(page.faq.length >= 2
        ? [
            {
              "@type": "FAQPage",
              mainEntity: page.faq.map((f) => ({
                "@type": "Question",
                name: f.q,
                acceptedAnswer: { "@type": "Answer", text: f.a },
              })),
            },
          ]
        : []),
    ],
  };
}

export default async function ComparePage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const page = comparePageBySlug(slug);
  if (!page) notFound();
  const ld = jsonLd(page);
  // 배정 점수 표는 계산기와 같은 자료를 쓴다 — 지침이 갱신되면 이 표도 함께 바뀐다.
  const offices = page.slug === "welfare-score" ? await loadWelfareOffices() : null;

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      {ld && <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(ld) }} />}
      <div className="mx-auto max-w-3xl px-4 py-10">
        <Breadcrumbs label="경로" separator="›" variant="supporting">
          <BreadcrumbItem href="/">홈</BreadcrumbItem>
          <BreadcrumbItem href="/compare">비교</BreadcrumbItem>
          <BreadcrumbItem isCurrent>{page.title}</BreadcrumbItem>
        </Breadcrumbs>

        <article className="mt-4 space-y-4">
          <Card elevation="low" padding={6}>
            <Heading level={1}>{page.title}</Heading>
            <div className="mt-3 space-y-2.5">
              {page.intro.map((paragraph) => (
                <Text key={paragraph} as="p" display="block" color="secondary" className="text-[15px] leading-[1.8]">
                  {paragraph}
                </Text>
              ))}
            </div>
          </Card>

          {offices && (
            <Card elevation="low" padding={6}>
              <Heading level={2} className="mb-3">배정 점수 표 (2026)</Heading>
              <WelfareScoreTable offices={offices} />
              <p className="mt-3 text-[13px] leading-relaxed text-[var(--text-subtle)]">
                내 근속·가족 수로 계산한 값은{" "}
                <Link href="/calculator/welfare" className="underline underline-offset-2 text-[var(--accent-dark)]">
                  맞춤형복지 점수 계산기
                </Link>
                에서 바로 볼 수 있어요.
              </p>
            </Card>
          )}

          {page.sections.map((section) => (
            <Card key={section.heading} elevation="low" padding={6}>
              <Heading level={2} className="mb-3">{section.heading}</Heading>
              <div className="space-y-2.5">
                {section.paragraphs.map((paragraph) => (
                  <Text key={paragraph} as="p" display="block" color="secondary" className="text-[15px] leading-[1.8]">
                    {paragraph}
                  </Text>
                ))}
              </div>
              {section.table && (
                <div className="mt-4 overflow-x-auto rounded-xl border border-[var(--border)]">
                  <table className="w-full min-w-[560px] border-collapse text-left text-[13.5px] leading-relaxed">
                    <thead>
                      <tr className="bg-[var(--surface-subtle)]">
                        {section.table.columns.map((column) => (
                          <th key={column} scope="col" className="border-b border-[var(--border)] px-3 py-2.5 font-semibold text-[var(--text)]">
                            {column}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {section.table.rows.map((row) => (
                        <tr key={row[0]} className="align-top">
                          <th scope="row" className="border-b border-[var(--border)] px-3 py-2.5 font-medium text-[var(--text)]">
                            {row[0]}
                          </th>
                          {row.slice(1).map((cell, i) => (
                            <td key={i} className="border-b border-[var(--border)] px-3 py-2.5 text-[var(--text-muted)]">
                              {cell}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {section.note && (
                <p className="mt-3 text-[12.5px] leading-relaxed text-[var(--text-subtle)]">{section.note}</p>
              )}
            </Card>
          ))}

          {/* 본문 중간 광고 — 표와 FAQ 사이 한 곳 (비교 페이지는 footer·레일 포함 3개) */}
          <AdGate surface="in-article" slot="post-mid" className="ad-banner-wrap my-8" />

          <Card elevation="low" padding={6} id="faq">
            <Heading level={2} className="mb-3">자주 묻는 질문</Heading>
            <div className="divide-y divide-[var(--border)]">
              {page.faq.map((item) => (
                <div key={item.q} className="py-3">
                  <p className="text-[15px] font-semibold leading-snug text-[var(--text)]">Q. {item.q}</p>
                  <p className="mt-1.5 text-sm leading-relaxed text-[var(--text-muted)]">{item.a}</p>
                </div>
              ))}
            </div>
          </Card>

          <Card elevation="low" padding={6}>
            <Heading level={2} className="mb-3">이어서 보면 좋은 곳</Heading>
            <ul className="space-y-2.5">
              {page.links.map((link) => (
                <li key={link.href}>
                  <Link href={link.href} className="text-[15px] font-medium text-[var(--accent-dark)] underline underline-offset-2">
                    {link.label} →
                  </Link>
                  {link.desc && <span className="ml-2 text-[13px] text-[var(--text-subtle)]">{link.desc}</span>}
                </li>
              ))}
            </ul>
            <p className="mt-4 text-xs leading-relaxed text-[var(--text-subtle)]">
              교원모아는 교육청 공식 사이트가 아닙니다. 근거 확인일 {page.updated} · 자료는 매일 아침 새로 수집해
              반영합니다 · 최종 판단은 소속 기관 담당자에게 확인하세요.
            </p>
          </Card>

          <div className="text-center">
            <Link href="/compare" className="text-sm text-[var(--text-subtle)] underline underline-offset-2">
              ← 다른 비교 보기
            </Link>
          </div>
        </article>
      </div>
    </div>
  );
}
