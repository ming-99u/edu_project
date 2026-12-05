/**
 * 계산기 구조화 데이터 — WebApplication + FAQPage (+ BreadcrumbList).
 *
 * 왜 넣나
 *  계산기는 "교직원 연가 일수 계산" 같은 질문에 바로 답하는 도구다. WebApplication 으로 표시하면
 *  검색·AI 가 "도구"로 인식하고, FAQPage 는 화면에 실제로 보이는 Q&A 를 그대로 마크업해
 *  답변 인용으로 이어진다(보이는 내용과 다른 FAQ 는 넣지 않는다 — 구글 가이드).
 *
 * 이 파일은 import 가 없다(tests/calc-seo.test.cjs 가 그대로 실행한다).
 */

export type CalculatorKey = "welfare" | "leave" | "childcare";

interface CalculatorSeo {
  slug: string;
  name: string;
  description: string;
  /** 화면에 실제로 있는 질문만 */
  faq: { q: string; a: string }[];
  keywords: string[];
}

export const CALCULATOR_SEO: Record<CalculatorKey, CalculatorSeo> = {
  welfare: {
    slug: "/calculator/welfare",
    name: "교직원 맞춤형복지 점수 계산기",
    description:
      "소속 교육청과 근속연수·부양가족·발령 시기를 넣으면 2026년 맞춤형복지 배정 점수(1점=1,000원)를 계산합니다. 지침 원문에서 확인한 교육청은 그 값을, 나머지 교육청은 국가 기준 참고값으로 계산합니다.",
    keywords: ["맞춤형복지 점수 계산기", "복지점수 계산", "교육청 맞춤형복지", "복지포인트 계산"],
    faq: [
      {
        q: "맞춤형복지 점수는 어떻게 계산하나요?",
        a: "기본복지점수 + 근속점수 + 가족점수에, 해당하면 신규임용·저경력·건강검진 점수를 더하고, 올해 발령이면 기본·근속·가족 점수를 근무 개월 수만큼 월할로 계산합니다. 1점은 1,000원입니다.",
      },
      {
        q: "교육청마다 점수가 다른가요?",
        a: "네. 기본·근속·가족 점수는 교육청 업무처리 지침이 정합니다. 2026년 지침 기준으로 서울은 기본 1,100점·배우자 200점, 경기는 1,050점·배우자 100점, 충북은 1,000점, 제주는 950점이며, 인사혁신처 국가 기준은 기본 400점·배우자 100점입니다.",
      },
      {
        q: "확인하지 못한 교육청은 어떤 값인가요?",
        a: "국가 기준 구조로 계산한 참고값입니다. 화면에 '(참고)'로 표시하며, 실제 배정 점수는 맞춤형복지포털의 내 배정 점수나 학교(기관) 복무 담당자에게 확인해야 합니다.",
      },
      {
        q: "기간제교원도 계산할 수 있나요?",
        a: "네. 기간제 교원·교육공무직을 선택하고 계약 기간(개월)을 넣으면, 1년 미만 계약은 기본·근속·가족 점수를 월할로 계산합니다. 신규임용·저경력·건강검진 점수는 월할하지 않습니다.",
      },
    ],
  },
  leave: {
    slug: "/calculator/leave",
    name: "교직원 연가 일수 계산기",
    description:
      "임용일을 넣으면 「지방공무원 복무규정」 제7조 표로 올해 연가 일수와 남은 연가, 연가보상 가능 일수(20일 상한)를 계산합니다. 유사경력 가산과 시간선택제 환산도 반영합니다.",
    keywords: ["연가 일수 계산기", "교직원 연가", "지방공무원 연가", "연가보상 일수"],
    faq: [
      {
        q: "연가는 재직기간에 따라 어떻게 달라지나요?",
        a: "「지방공무원 복무규정」 제7조 표에 따라 재직 1년 미만 11일, 1~3년 미만 15일, 3~4년 미만 16일, 4~5년 미만 17일, 5~6년 미만 20일, 6년 이상 21일입니다.",
      },
      {
        q: "연가보상은 며칠까지 받을 수 있나요?",
        a: "연가보상비를 지급할 수 있는 연가 일수는 20일을 초과할 수 없습니다. 8시간 미만의 잔여 연가는 보상하지 않고 이월·저축합니다.",
      },
      {
        q: "교원도 같은 표로 계산되나요?",
        a: "교원은 「교원휴가에 관한 예규」를 따르므로 계산 결과는 참고값입니다. 정확한 일수와 방학 중 처리 방식은 학교 복무 담당자에게 확인하세요.",
      },
    ],
  },
  childcare: {
    slug: "/calculator/childcare-time",
    name: "육아시간 계산기",
    description:
      "자녀 생년월일과 사용한 개월을 넣으면 「지방공무원 복무규정」 제7조의7⑧ 기준으로 남은 육아시간(자녀 1명당 36개월, 1일 최대 2시간)을 계산합니다.",
    keywords: ["육아시간 계산기", "교직원 육아시간", "36개월 육아시간", "초등학교 2학년 육아시간"],
    faq: [
      {
        q: "육아시간은 얼마나 쓸 수 있나요?",
        a: "만 8세 이하(또는 초등학교 2학년 이하) 자녀 1명당 총 36개월 범위에서, 1일 최대 2시간입니다.",
      },
      {
        q: "하루 2시간을 다 쓸 수 없는 경우가 있나요?",
        a: "1일 근무시간이 4시간 이하인 날은 1일 1시간만 쓸 수 있습니다. 시간선택제로 주당 근무시간이 짧으면 이 기준에 해당할 수 있습니다.",
      },
      {
        q: "육아휴직과 함께 쓸 수 있나요?",
        a: "육아시간은 육아휴직·모성보호시간과 별개 제도입니다. 다만 실제 사용 가능 기간은 소속 기관 복무 담당자에게 확인하세요.",
      },
    ],
  },
};

/** 사이트 정보 — 호출부(페이지)가 넘긴다. 이 파일이 lib/site 를 import 하지 않게(테스트가 그대로 실행) */
export interface SiteInfo {
  url: string;
  name: string;
}

/** 계산기 페이지에 넣을 JSON-LD — 화면에 보이는 도구·FAQ 만 */
export function calculatorJsonLd(key: CalculatorKey, site: SiteInfo): Record<string, unknown> {
  const calc = CALCULATOR_SEO[key];
  const url = `${site.url}${calc.slug}`;
  const graph: Record<string, unknown>[] = [
    {
      "@type": "WebApplication",
      "@id": `${url}#app`,
      name: calc.name,
      description: calc.description,
      url,
      applicationCategory: "UtilitiesApplication",
      operatingSystem: "Web",
      browserRequirements: "JavaScript",
      inLanguage: "ko-KR",
      isAccessibleForFree: true,
      offers: { "@type": "Offer", price: 0, priceCurrency: "KRW" },
      publisher: { "@type": "Organization", name: site.name, url: site.url },
      keywords: calc.keywords.join(", "),
    },
    {
      "@type": "BreadcrumbList",
      itemListElement: [
        { "@type": "ListItem", position: 1, name: "홈", item: site.url },
        { "@type": "ListItem", position: 2, name: "계산기", item: `${site.url}/calculator` },
        { "@type": "ListItem", position: 3, name: calc.name, item: url },
      ],
    },
    {
      "@type": "FAQPage",
      "@id": `${url}#faq`,
      mainEntity: calc.faq.map((item) => ({
        "@type": "Question",
        name: item.q,
        acceptedAnswer: { "@type": "Answer", text: item.a },
      })),
    },
  ];
  return { "@context": "https://schema.org", "@graph": graph };
}
