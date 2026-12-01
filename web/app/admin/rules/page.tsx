/**
 * 운영자 화면 — 2차 가공 규칙 편집 (/admin/rules)
 * 규칙은 Supabase edu_refine_rules 에 있고, 이 화면이 그 행을 읽고 쓴다.
 * 파이프라인의 규칙 추출(refine.py)은 코드로 고정돼 있고, 이 화면의 규칙 본문은 AI 2차 가공 단계의 지침으로 쓴다
 * (지금 자동 단계는 규칙 추출만 한다 — docs/refine-rules.md).
 * 색인·광고 없음 (lib/ad-policy.ts 의 /admin 규칙, robots noindex).
 */
import { Breadcrumbs, BreadcrumbItem } from "@astryxdesign/core/Breadcrumbs";
import type { Metadata } from "next";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { redirect } from "next/navigation";
import { currentAdmin } from "@/lib/admin";
import RulesEditor from "./RulesEditor";
import BackButton from "@/components/BackButton";

export const metadata: Metadata = {
  title: "2차 가공 규칙 (운영자)",
  robots: { index: false, follow: false },
};

export const dynamic = "force-dynamic";

export default async function AdminRulesPage() {
  const admin = await currentAdmin();
  if (!admin) redirect("/auth/login?callbackUrl=/admin/rules");

  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <BackButton fallback="/admin" className="mb-4" />
      <div className="mb-3">
        <Breadcrumbs label="경로" separator="›" variant="supporting">
        <BreadcrumbItem href="/">홈</BreadcrumbItem>
<BreadcrumbItem href="/admin">운영자</BreadcrumbItem>
<BreadcrumbItem isCurrent>2차 가공 규칙</BreadcrumbItem>
      </Breadcrumbs>
      </div>
      <header className="mb-6">
        <Heading level={1}>2차 가공 규칙</Heading>
        <Text as="p" display="block" color="secondary" className="mt-2 max-w-3xl">
          2차 가공(pipeline)이 이 규칙을 매 호출마다 새로 읽어요. 저장하면 바로 다음 가공부터 적용되고, 이전 버전은 이력으로 남아 되돌릴 수 있어요.
          화면 문구·표로 만든 값은 저장소의 파이프라인 코드(<code>pipeline/src/edu_data/refine.py</code>)가 기준이라, 여기서 바꾼 내용이 자동으로 들어가지 않아요.
        </Text>
        <Text as="p" display="block" color="secondary" className="mt-1">로그인: {admin}</Text>
      </header>
      <RulesEditor />
    </div>
  );
}
