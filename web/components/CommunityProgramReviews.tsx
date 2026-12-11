"use client";

/**
 * 자료 상세의 "실무 팁" 칸 — 결재·서류·시스템에서 막힌 점과 해결법을 회원이 남긴다.
 *
 * 제목에 건수를 붙이던 자리는 `질문1` 처럼 숫자가 라벨에 붙어 보였다 — 이제 구분자와 단위를 붙인다.
 * 이 칸에는 회원이 직접 쓴 글만 온다 — 결과(승인/탈락)가 아니라 절차에서 막힌 점을 묻는다.
 *
 * 규칙 (lib/community-rules.ts · lib/community.ts 와 같은 규칙)
 *  - 읽기: 실무 팁은 **누구나 전문**(블러·잠금 없음, 2026-11-30 부터). 건의·제보는 작성자·관리자만 본다.
 *  - 쓰기: 로그인 회원만. 비로그인은 "로그인하고 쓰기" 버튼으로 로그인 화면에 보낸다.
 *
 * 상세 페이지는 5분 캐시(ISR)라 회원별 화면을 서버에서 그릴 수 없다. 그래서 처음 그림(초기 HTML)은
 * 서버가 만든 판을 쓰고, 로그인 상태·새 글은 이 컴포넌트가 API 로 다시 받아 덮는다.
 */
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { useCallback, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { useSession } from "next-auth/react";
import CommunityComposer from "./CommunityComposer";
import CommunityPostCard from "./CommunityPostCard";
import type { CommunityPost, PostList } from "@/lib/community-types";

interface Props {
  programId: string;
  programName: string;
  /**
   * 서버가 미리 그려 준 판. 2026-11-25 부터 상세 페이지는 이 값을 넘기지 않는다 —
   * 서버 렌더에서 글 목록 조회까지 하면 ISR 재생성 CPU 가 커지기 때문에, 이 칸은 브라우저가 받아 그린다.
   * 없으면 글을 받아 오는 동안 자리만 잡아 둔다(빈 목록 문구가 깜박이지 않게).
   */
  initial?: PostList;
  /**
   * 바로 위 "현장 팁" 칸에 쌓인 수 — 있으면 "아직 등록된 글이 없어요"라고 쓰지 않는다.
   * 2026-12-11: 현장 팁 6건이 같은 화면에 있는데 "아직 등록된 실무 팁이 없어요"가 뜨는 모순.
   */
  fieldTipCount?: number;
}

export default function CommunityProgramReviews({
  programId,
  programName,
  initial,
  fieldTipCount = 0,
}: Props) {
  const { status } = useSession();
  const pathname = usePathname();
  const [data, setData] = useState<PostList | null>(initial ?? null);
  const [writing, setWriting] = useState(false);
  const [editing, setEditing] = useState<CommunityPost | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loggedIn = status === "authenticated";
  const loginHref = `/auth/login?callbackUrl=${encodeURIComponent(`${pathname}#community`)}`;

  const load = useCallback(async () => {
    try {
      const res = await fetch(`/api/community/posts?program_id=${encodeURIComponent(programId)}`, { cache: "no-store" });
      if (!res.ok) return;
      setData((await res.json()) as PostList);
    } catch {
      /* 화면은 서버가 그린 초기값을 그대로 둔다 */
    }
  }, [programId]);

  useEffect(() => {
    if (status === "loading") return;
    void load();
  }, [status, load]);

  async function remove(post: CommunityPost) {
    if (!window.confirm("이 글을 지울까요? 달린 댓글도 함께 지워져요.")) return;
    const res = await fetch(`/api/community/posts/${post.id}`, { method: "DELETE" });
    if (!res.ok) {
      setNotice("글을 지우지 못했어요. 잠시 뒤 다시 시도해 주세요.");
      return;
    }
    setNotice("글을 지웠어요.");
    await load();
  }

  // 아직 글을 받아 오는 중 — 이 칸의 제목과 같은 모양으로 자리만 잡아 둔다
  if (!data) {
    return (
      <section id="community" aria-labelledby="community-heading" className="scroll-mt-20">
        <Card variant="muted" padding={6}>
          <VStack gap={3}>
            <Heading level={2} id="community-heading">실무 팁</Heading>
            <Text as="p" display="block" size="sm" color="secondary">실무 팁을 불러오고 있어요…</Text>
          </VStack>
        </Card>
      </section>
    );
  }

  const total = Math.max(data.total, data.items.length);

  return (
    <section id="community" aria-labelledby="community-heading" className="scroll-mt-20">
      <Card variant="muted" padding={6}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <VStack gap={1}>
            <Heading level={2} id="community-heading">
              실무 팁
              {total > 0 && (
                <span className="ml-2 align-middle text-[15px] font-semibold tracking-normal text-[var(--accent-dark)]">
                  · {total}건
                </span>
              )}
            </Heading>
            <Text as="p" display="block" size="sm" color="secondary">
              이 자료를 처리하며 막혔던 지점과 해결법을 회원이 남긴 칸이에요.
              결재선·서류·시스템에서 헤맨 부분을 적어 주세요.
            </Text>
          </VStack>
          {loggedIn ? (
            <Button label={writing ? "닫기" : "팁 남기기"} variant="secondary" onClick={() => { setEditing(null); setWriting((v) => !v); }} />
          ) : (
            <Button label="로그인하고 쓰기" variant="secondary" href={loginHref} />
          )}
        </div>

        {notice && (
          <div className="mt-3">
            <Banner status="info" title={notice} role="status" />
          </div>
        )}

        {writing && loggedIn && (
          <div className="mt-4">
            <CommunityComposer
              key={editing?.id ?? "new"}
              programId={programId}
              programName={programName}
              editing={editing}
              onSaved={async () => { setWriting(false); setEditing(null); setNotice(editing ? "글을 고쳤어요." : "팁을 남겼어요. 고마워요!"); await load(); }}
              onCancel={() => { setWriting(false); setEditing(null); }}
            />
          </div>
        )}

        {data.items.length > 0 ? (
          <ul className="mt-4 space-y-2.5">
            {data.items.map((post) => (
              <li key={post.id}>
                <CommunityPostCard
                  post={post}
                  href={`/community/${post.id}`}
                  onEdit={loggedIn ? (p) => { setEditing(p); setWriting(true); } : undefined}
                  onDelete={loggedIn ? remove : undefined}
                />
              </li>
            ))}
          </ul>
        ) : null}

        {!data.ready ? (
          <Card padding={6} className="mt-4">
            <Text as="p" display="block" justify="center" size="sm" color="secondary">
              회원 게시판을 준비하고 있어요. 곧 이 자리에서 실무 팁을 볼 수 있어요.
            </Text>
          </Card>
        ) : data.items.length === 0 ? (
          <Card className="mt-4">
            <EmptyState
              isCompact
              title={fieldTipCount > 0 ? "회원이 남긴 글은 아직 없어요" : "아직 등록된 실무 팁이 없어요"}
              description={
                fieldTipCount > 0
                  ? `위에 정리한 현장 팁 ${fieldTipCount}건은 공개 글을 읽고 다시 쓴 것이에요. 회원이 직접 남긴 글은 아직 없으니, 첫 번째로 남겨 주세요.`
                  : "첫 팁을 남기면 같은 일을 하는 다음 사람에게 가장 큰 도움이 돼요."
              }
              actions={
                loggedIn ? (
                  <Button label="첫 팁 남기기" variant="secondary" onClick={() => setWriting(true)} />
                ) : (
                  <Button label="로그인하고 첫 팁 남기기" variant="secondary" href={loginHref} />
                )
              }
            />
          </Card>
        ) : null}
      </Card>
    </section>
  );
}
