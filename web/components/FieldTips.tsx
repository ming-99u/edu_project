import { Badge } from "@astryxdesign/core/Badge";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import Link from "next/link";
import { FIELD_TIPS_NOTE, reviewTopicLabel, tipExcerpt, topicCalculator, type ProgramReview } from "@/lib/reviews";

/**
 * 공고 상세의 "현장 후기·신청 팁".
 *
 * 파이프라인이 공개 글을 읽고 다시 쓴 팁을 보여 준다. 회원이 쓴 실무 팁(CommunityProgramReviews)과
 * 다른 칸이라 따로 둔다 — 회원 글에는 댓글·작성이 붙지만 이 칸은 읽기만 한다.
 */
export default function FieldTips({ reviews, topic }: { reviews: ProgramReview[]; topic?: string }) {
  if (!reviews.length) return null;
  return (
    <section id="field-tips" aria-labelledby="field-tips-heading">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Heading level={2} id="field-tips-heading">현장 후기·신청 팁</Heading>
        <Badge variant="info" label={`${reviews.length}건`} />
      </div>
      <div className="space-y-3">
        {reviews.map((review) => (
          <Card key={review.id} elevation="low" padding={5}>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="neutral" label={reviewTopicLabel(review.topic || topic)} />
              <Text as="span" size="sm" color="secondary">{review.headline}</Text>
            </div>
            <Text as="p" display="block" className="mt-2 text-[15px] leading-[1.8] text-[var(--text)]">{review.body}</Text>
          </Card>
        ))}
      </div>
      <Text as="p" display="block" size="sm" color="secondary" className="mt-2">{FIELD_TIPS_NOTE}</Text>
      <div className="mt-2">
        <Link href="/community" className="text-[13px] font-semibold text-[var(--accent-dark)] underline-offset-2 hover:underline">실무 팁·공유 게시판에서 더 보기 →</Link>
      </div>
    </section>
  );
}

/** 목록·게시판용 한 줄 카드 — 공고로 가는 링크가 붙는다 */
export function FieldTipCard({ review }: { review: ProgramReview }) {
  const href = review.program_slug ? `/post/${encodeURIComponent(review.program_slug)}` : null;
  // 공고가 없는 주제 팁(program_id null)은 같은 주제의 계산기로 이어 준다(2026-12-26)
  const calculator = href ? null : topicCalculator(review.topic);
  return (
    <Card elevation="low" padding={4}>
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="neutral" label={reviewTopicLabel(review.topic)} />
        {review.program_name && (
          <Text as="span" size="sm" color="secondary" className="min-w-0 truncate">
            {href ? <Link href={href} className="underline-offset-2 hover:underline">{review.program_name}</Link> : review.program_name}
          </Text>
        )}
      </div>
      <Text as="p" display="block" size="sm" weight="semibold" className="mt-2">{review.headline}</Text>
      <Text as="p" display="block" size="sm" color="secondary" className="mt-1">{tipExcerpt(review.body, 110)}</Text>
      {calculator ? (
        <Link
          href={calculator.href}
          className="mt-2 inline-block text-[13px] font-semibold text-[var(--accent-dark)] underline-offset-2 hover:underline"
        >
          {calculator.label} →
        </Link>
      ) : null}
    </Card>
  );
}
