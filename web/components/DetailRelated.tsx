"use client";

/**
 * 상세 페이지 하단 — "원문에서 바뀐 내용" · "같은 교육청의 다른 자료" · "이런 자료도 있어요".
 *
 * 서버 HTML 에서 빼고 브라우저에서 그리는 이유 (2026-11-25)
 *  - 이 칸들은 조회 3~4번(같은 지역 80행 + 같은 분야 + 폴백 + 변경 이력)과 카드 4~8장을 더 쓰는,
 *    상세 페이지에서 가장 무거운 부분이었다. Workers 무료 플랜은 요청당 CPU 10ms 라
 *    그 무게 때문에 ISR 재생성이 실패한 글(142건 중 21건, 그중 10건은 25분 넘게)이 STALE 에 고정됐다.
 *    본문·한눈에 보기·자격 확인·FAQ 같은 SEO 본문은 서버 HTML 에 그대로 두고 탐색용 카드만 옮겼다.
 *  - 대신 페이지가 캐시에 고정돼 있어도 이 목록은 10분 캐시 API 에서 받으므로 늘 최신이다.
 *
 * 두 자리(변경 이력 / 추천 카드)에 따로 그리지만 요청은 한 번만 나간다 — 같은 주소의 약속을 모듈에서 재사용한다.
 */
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { Badge } from "@astryxdesign/core/Badge";
import Link from "next/link";
import { useEffect, useState } from "react";
import ProgramCard from "./ProgramCard";
import ProgramChanges from "./ProgramChanges";
import type { ProgramChange, ProgramRecord } from "@/lib/db";
import { deadlineDisplay } from "@/lib/deadline";
import { docKind } from "@/lib/doc-type";

export interface DetailRelatedQuery {
  slug: string;
  category?: string;
  /** 시도 (예: "서울") — 같은 지역 조회 기준 */
  region?: string;
  /** 시군구 (예: "관악구") — 있으면 그 시군구를 먼저 */
  district?: string;
  programId?: string;
  /** 지금 글의 제목 — 추천 점수의 핵심 키워드로 쓴다 (제목·요약이 겹치는 자료를 먼저) */
  title?: string;
}

interface Payload {
  same: ProgramRecord[];
  related: ProgramRecord[];
  changes: ProgramChange[];
}

const EMPTY: Payload = { same: [], related: [], changes: [] };

/** 같은 페이지에서 두 번 불러도 요청은 한 번 — 주소별 약속을 기억한다 */
const inflight = new Map<string, Promise<Payload>>();

function load(q: DetailRelatedQuery): Promise<Payload> {
  const params = new URLSearchParams({ slug: q.slug });
  if (q.category) params.set("cat", q.category);
  if (q.region) params.set("region", q.region);
  if (q.district) params.set("district", q.district);
  if (q.programId) params.set("id", q.programId);
  if (q.title) params.set("title", q.title);
  const url = `/api/post/related?${params.toString()}`;
  const hit = inflight.get(url);
  if (hit) return hit;
  const promise = fetch(url)
    .then((res) => (res.ok ? (res.json() as Promise<Payload>) : EMPTY))
    .then((json) => ({ ...EMPTY, ...json }))
    .catch(() => EMPTY);
  inflight.set(url, promise);
  return promise;
}

function useDetailRelated(q: DetailRelatedQuery): Payload | null {
  const [data, setData] = useState<Payload | null>(null);
  const { slug, category, region, district, programId, title } = q;
  useEffect(() => {
    let alive = true;
    void load({ slug, category, region, district, programId, title }).then((json) => {
      if (alive) setData(json);
    });
    return () => {
      alive = false;
    };
  }, [slug, category, region, district, programId, title]);
  return data;
}

/** 공고 원문이 바뀐 이력 — 예전에는 해설 아래, "신청 전에 같이 보면 좋아요" 위에 있었다 */
export function DetailChanges(props: DetailRelatedQuery) {
  const data = useDetailRelated(props);
  return <ProgramChanges changes={data?.changes ?? []} />;
}

interface ProgramsProps extends DetailRelatedQuery {
  /** 화면 제목용 지역 표기 (예: "서울 관악구") */
  regionLabel?: string;
  regionHref?: string | null;
  categoryHref?: string | null;
  categoryLabel?: string;
  color: string;
}

export default function DetailPrograms({
  slug,
  category,
  region,
  district,
  programId,
  title,
  regionLabel,
  regionHref,
  categoryHref,
  categoryLabel,
  color,
}: ProgramsProps) {
  const data = useDetailRelated({ slug, category, region, district, programId, title });
  if (!data) return null;
  const { same, related } = data;

  return (
    <>
      {same.length > 0 && (
        <section className="mt-8">
          <Heading level={2} className="mb-4">
            <span className="mr-2 w-1 h-4 rounded-full inline-block align-middle" style={{ backgroundColor: color }} />
            {regionLabel}에서 받을 수 있는 다른 지원
          </Heading>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {same.map((rec) => (
              <ProgramCard key={rec.id} data={rec as Parameters<typeof ProgramCard>[0]["data"]} />
            ))}
          </div>
          {regionHref && (
            <div className="mt-4 text-center">
              <Button href={regionHref} label={`${regionLabel} 자료 전체 보기 →`} />
            </div>
          )}
        </section>
      )}

      {related.length > 0 && (
        <section className="mt-8">
          <Heading level={2} className="mb-4">
            <span className="mr-2 w-1 h-4 rounded-full inline-block align-middle" style={{ backgroundColor: color }} />
            이런 자료도 있어요
          </Heading>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {related.map((rec) => (
              <ProgramCard key={rec.id} data={rec as Parameters<typeof ProgramCard>[0]["data"]} />
            ))}
          </div>
          {categoryHref && categoryLabel && (
            <div className="mt-4 text-center">
              <Button href={categoryHref} label={`${categoryLabel} 자료 전체 보기 →`} />
            </div>
          )}
        </section>
      )}
    </>
  );
}

/**
 * 마감된 자료 상단 안내 바로 아래 "지금 볼 수 있는 비슷한 자료 3건".
 *
 * 마감 안내만 있어 보면 "그래서 지금 뭐 하지"가 남는다. 상세 하단과 **같은 점수식**
 * (lib/recommend.ts — 교육청·분야·키워드·마감임박)으로 고른 3건을 안내 바로 밑에 두어
 * 링크 한 번으로 지금 볼 수 있는 자료에 이어지게 한다. 목록은 상세 하단과 같은 API 를 쓴다(요청 한 번).
 */
export function ExpiredNearby(props: DetailRelatedQuery) {
  const data = useDetailRelated(props);
  const items = (data?.related ?? []).slice(0, 3);
  if (!items.length) return null;
  return (
    <Card elevation="low" padding={5}>
      <Heading level={2}>지금 볼 수 있는 비슷한 자료</Heading>
      <p className="mt-1 text-[13px] text-[var(--text-subtle)]">
        이 자료와 분야·대상이 가까운, 신청 기간이 지나지 않은 자료예요.
      </p>
      <ul className="mt-3 divide-y divide-[var(--border)]">
        {items.map((rec) => {
          // 자료형(지침)의 마감일 칸은 청구·신청 마감 — 공고처럼 D-day 를 세지 않는다 (2026-12-31)
          const guideDoc = docKind(rec.fields.사업명) !== "notice";
          const dl = deadlineDisplay(guideDoc ? null : rec.fields.마감일, null);
          return (
            <li key={rec.id} className="py-2.5">
              <div className="flex items-start justify-between gap-2">
                <Link
                  href={`/post/${encodeURIComponent(rec.fields.슬러그 ?? "")}`}
                  className="min-w-0 text-[14.5px] font-semibold leading-snug text-[var(--text)] underline-offset-2 hover:underline"
                >
                  {rec.fields.사업명}
                </Link>
                <Badge variant={dl.days !== null && dl.days <= 7 ? "error" : "neutral"} label={dl.dday} />
              </div>
              <p className="mt-0.5 text-[12.5px] text-[var(--text-subtle)]">
                {[rec.fields.시도, rec.fields.카테고리].filter(Boolean).join(" · ")}
              </p>
            </li>
          );
        })}
      </ul>
      <p className="mt-2 text-[13px]">
        <Link href="/open" className="text-[var(--accent-dark)] underline underline-offset-2">
          지금 볼 수 있는 자료 전체 보기 →
        </Link>
      </p>
    </Card>
  );
}
