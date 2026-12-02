import type { CommunityPost } from "./community-types";

/**
 * 살아 있는 자료 id→slug 표를 받아, 없는 자료의 링크(programSlug)만 지운다.
 *
 * 왜: 게시판 글은 쓸 때 `program_slug` 를 복사해 둔다. 그 뒤 자료가 내려가면(품질 검증 미달·마감 정리)
 * 게시판 목록·글에서 `/post/<slug>` 링크가 404 로 열린다(2026-12-02 라이브에서 확인 —
 * `/community` 의 '경기도교육청, 학교 기간제·단시간근로자…' 링크).
 * 자료명(programName)은 남기고 링크만 지워, 화면은 이름을 글자로 보여 준다.
 *
 * 순수 함수 — DB 없이 테스트한다(tests/community-program-link.test.cjs).
 */
export function dropDeadProgramSlugs(
  posts: CommunityPost[],
  live: { get(id: string): string | null | undefined },
): CommunityPost[] {
  return posts.map((post) => {
    if (!post.programSlug) return post;
    const slug = post.programId ? live.get(post.programId) ?? null : null;
    return slug === post.programSlug ? post : { ...post, programSlug: slug };
  });
}

/**
 * 같은 규칙을 현장 팁(후기)에 적용한다 — 후기 행도 `program_slug` 를 복사해 두고,
 * 자료가 내려간 뒤에도 그대로 남아 `/community` 의 '현장 후기·신청 팁' 카드가 404 로 열린다
 * (2026-12-02 라이브에서 확인 — 게시판 글만 고친 뒤에도 팁 카드에 같은 죽은 링크가 남아 있었다).
 *
 * 후기 칸은 snake_case(program_id·program_slug)라 따로 둔다. 순수 함수.
 */
export function dropDeadReviewSlugs<T extends { program_id?: string | null; program_slug?: string | null }>(
  rows: T[],
  live: { get(id: string): string | null | undefined },
): T[] {
  return rows.map((row) => {
    if (!row.program_slug) return row;
    const slug = row.program_id ? live.get(row.program_id) ?? null : null;
    return slug === row.program_slug ? row : { ...row, program_slug: slug };
  });
}
