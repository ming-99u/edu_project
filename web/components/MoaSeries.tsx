/**
 * 모아 시리즈 — 같은 운영자의 네 사이트를 서로 잇는다 (2026-12-04).
 *
 * 복지모아·비즈모아·교원모아·공공임대모아는 주제만 다르고 구조가 같다. 푸터에 늘 같은 자리로 두고,
 * 문맥이 맞는 화면(육아휴직·복무)에는 복지모아 계산기로 한 줄 링크를 더 둔다.
 * 사이트 사이 이동이라 next/link 가 아니라 <a> 다 (도메인이 다르다).
 */
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";

export type MoaSiteKey = "gov" | "biz" | "edu" | "home";

export const MOA_SITES: { key: MoaSiteKey; name: string; url: string; desc: string }[] = [
  { key: "gov", name: "복지모아", url: "https://gov.mmiinngg.com", desc: "정부지원사업·복지" },
  { key: "biz", name: "비즈모아", url: "https://biz.mmooaa.com", desc: "소상공인 정책자금" },
  { key: "edu", name: "교원모아", url: "https://edu.mmooaa.com", desc: "교직원 복지·복무" },
  { key: "home", name: "공공임대모아", url: "https://home.mmooaa.com", desc: "공공임대·청약" },
];

/** 푸터의 '모아 시리즈' — 지금 보고 있는 사이트(current)는 링크 없이 표시 */
export function MoaSeriesFooter({ current }: { current: MoaSiteKey }) {
  return (
    <div className="mb-8">
      <Heading level={3} className="eyebrow mb-3">모아 시리즈</Heading>
      <ul className="grid grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-4">
        {MOA_SITES.map((s) => (
          <li key={s.key}>
            {s.key === current ? (
              <>
                <Text display="block" size="sm" weight="bold">{s.name}</Text>
                <Text display="block" size="sm" color="secondary">{s.desc}</Text>
              </>
            ) : (
              <a href={s.url} className="group block" rel="noopener">
                <Text display="block" size="sm" weight="semibold" color="secondary" className="group-hover:text-[var(--accent-dark)] group-hover:underline">
                  {s.name} ↗
                </Text>
                <Text display="block" size="sm" color="secondary">{s.desc}</Text>
              </a>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * 문맥 링크 — 교원모아의 육아·휴직 자료를 보던 사람에게 복지모아의 육아 계산기로.
 * 교직원도 부모급여·육아휴직 급여를 받는다. 교육청 자료에는 금액 계산이 없어 계산기로 이어 준다.
 */
export function MoaCrossLink() {
  return (
    <a
      href="https://gov.mmiinngg.com/calculator/parental-leave"
      rel="noopener"
      className="group block rounded-xl border border-[var(--border)] bg-[var(--bg-subtle,#faf9f7)] p-4 transition-colors hover:border-[var(--border-strong)]"
    >
      <span className="block text-[13px] font-semibold text-[var(--text-subtle)]">육아휴직 급여가 얼마인지 궁금하다면</span>
      <span className="mt-0.5 flex items-center justify-between gap-2 text-[14.5px] font-semibold text-[var(--text)]">
        복지모아에서 육아휴직 급여 계산하기
        <span aria-hidden="true" className="transition-transform group-hover:translate-x-0.5">↗</span>
      </span>
      <span className="mt-1 block text-[13px] leading-relaxed text-[var(--text-subtle)]">
        통상임금과 휴직 기간을 넣으면 달마다 받는 금액을 계산해요. 부모급여·아동수당도 함께 볼 수 있어요.
      </span>
    </a>
  );
}
