import Link from "next/link";
import { Card } from "@astryxdesign/core/Card";

/**
 * 자료 상세 → 계산기·비교 가이드 동선.
 *
 * 공고는 마감되면 검색에서 사라지지만 "내 점수·연가는 얼마인가"는 계속 찾는다.
 * 분야에 맞는 계산기와 비교 글을 상세 첫머리에서 이어 줘, 자료를 읽은 사람이
 * 바로 자기 숫자를 확인하고 비교 글로 넘어가게 한다.
 */

interface GuideLink {
  href: string;
  label: string;
  note: string;
}

const BY_CATEGORY: Record<string, GuideLink[]> = {
  맞춤형복지: [
    { href: "/calculator/welfare", label: "내 맞춤형복지 점수 계산", note: "근속연수·부양가족·자녀 수로 점수와 예상 금액을 계산해요." },
    { href: "/compare/welfare-score", label: "17개 교육청 배점 비교", note: "같은 조건이라도 교육청마다 점수가 달라요." },
  ],
  "복무·휴가": [
    { href: "/calculator/leave", label: "내 연가 일수 계산", note: "임용일과 재직기간으로 올해 연가 일수를 계산해요." },
    { href: "/calculator/childcare-time", label: "육아시간 사용 시간 계산", note: "자녀 생년월일로 남은 육아시간을 계산해요." },
    { href: "/compare/leave-vs-sick-leave", label: "연가·병가 차이 비교", note: "일수·진단서·보상 기준이 어떻게 다른지 정리했어요." },
  ],
  "수당·급여": [
    { href: "/calculator/welfare", label: "맞춤형복지 점수 계산", note: "수당과 함께 받는 복지점수를 미리 계산해 보세요." },
    { href: "/compare", label: "교육청별 복지·복무 기준 비교", note: "같은 제도도 교육청 지침에 따라 조건이 달라요." },
  ],
  "기간제·공무직": [
    { href: "/compare/regular-vs-fixed-term", label: "정규·기간제 복지·복무 비교", note: "기간제교원에게 적용되는 기준을 나란히 봐요." },
    { href: "/calculator/leave", label: "내 연가 일수 계산", note: "계약 기간에 따른 연가 일수를 계산해요." },
    { href: "/calculator/welfare", label: "맞춤형복지 점수 계산", note: "기간제에게 적용되는 배점을 확인해요." },
  ],
};

const FALLBACK: GuideLink[] = [
  { href: "/calculator", label: "복지점수·연가·육아시간 계산기", note: "내 조건을 넣으면 바로 계산해요." },
  { href: "/compare", label: "교육청별 기준 비교", note: "교육청마다 다른 배점·복무 기준을 표로 정리했어요." },
];

export default function CompareLinks({ category }: { category?: string }) {
  const links = (category && BY_CATEGORY[category]) || FALLBACK;
  return (
    <Card elevation="low" padding={4}>
      <p className="text-[14px] font-bold text-[var(--text)]">숫자로 먼저 확인해 보세요</p>
      <p className="mt-0.5 text-[12.5px] leading-relaxed text-[var(--text-subtle)]">
        이 자료를 읽었다면, 내 조건으로 계산하고 교육청 기준과 비교해 두면 신청할 때 헛걸음이 줄어요.
      </p>
      <ul className="mt-3 divide-y divide-[var(--border)]">
        {links.map((link) => (
          <li key={link.href} className="py-2 first:pt-0 last:pb-0">
            <Link href={link.href} className="text-[13.5px] font-semibold text-[var(--accent-dark)] underline underline-offset-2">
              {link.label} →
            </Link>
            <p className="mt-0.5 text-[12px] leading-relaxed text-[var(--text-subtle)]">{link.note}</p>
          </li>
        ))}
      </ul>
    </Card>
  );
}
