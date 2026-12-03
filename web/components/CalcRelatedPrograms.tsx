"use client";

/**
 * 계산기 결과 아래 "내 교육청 자료" — 선택한 교육청의 복지·복무 자료 3~5건.
 *
 * 처음 화면은 서버가 그려 둔 목록(계산기 페이지의 SSR)을 보여 주고, 사용자가 교육청을 바꾸면
 * `/api/calc/related` 에서 그 교육청 자료를 받아 바꾼다. 계산기 자체는 여전히 브라우저에서만 계산한다.
 *
 * 왜 필요한가
 *  계산 결과만 보고 나가면 "그래서 어디서 확인하지"가 남는다. 같은 교육청의 운영지침·지침 첨부가
 *  바로 옆에 있으면 결과를 원문으로 확인하는 길이 생긴다(그 원문이 다시 검색 유입이 된다).
 */
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { SIDO_LIST } from "@/lib/regions";

export interface CalcRelatedItem {
  name: string;
  slug: string;
  category: string | null;
  region: string | null;
  summary: string | null;
  /** office = 고른 교육청 자료 · national = 전국 공통 · other = 다른 교육청 참고 */
  origin?: "office" | "national" | "other";
}

const KIND_CATEGORY_LINK: Record<string, { href: string; label: string }> = {
  welfare: { href: "/category/welfare", label: "맞춤형복지 자료 전체 보기" },
  leave: { href: "/category/leave", label: "복무·휴가 자료 전체 보기" },
  childcare: { href: "/category/leave", label: "복무·휴가 자료 전체 보기" },
};

export default function CalcRelatedPrograms({
  kind,
  office,
  officeLocked = false,
  initialOffice = "",
  initialItems,
}: {
  kind: "welfare" | "leave" | "childcare";
  /** 계산기가 이미 고른 교육청 (welfare) — 바뀌면 이 목록도 따라간다 */
  office?: string;
  /** true 면 교육청 선택 칸을 그리지 않는다 (계산기 안의 선택과 중복되지 않게) */
  officeLocked?: boolean;
  initialOffice?: string;
  initialItems: CalcRelatedItem[];
}) {
  const [picked, setPicked] = useState(office ?? initialOffice);
  const [items, setItems] = useState<CalcRelatedItem[]>(initialItems);
  const [loading, setLoading] = useState(false);
  const first = useRef(true);

  /** 계산기가 고른 교육청이 있으면 그 값이 화면 기준이다 — picked 는 계산기 없이 직접 고를 때만 쓴다 */
  const shownOffice = office ?? picked;

  useEffect(() => {
    const target = office ?? picked;
    if (first.current && target === initialOffice) {
      first.current = false;
      return;
    }
    first.current = false;
    let cancelled = false;
    setLoading(true);
    const params = new URLSearchParams({ kind });
    if (target) params.set("office", target);
    fetch(`/api/calc/related?${params.toString()}`)
      .then((res) => (res.ok ? res.json() : { items: [] }))
      .then((data: { items?: CalcRelatedItem[] }) => {
        if (!cancelled) setItems(Array.isArray(data.items) ? data.items : []);
      })
      .catch(() => {
        if (!cancelled) setItems([]);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // office 가 있으면 그 값이 기준, 없으면 사용자가 고른 값
  }, [office, picked, kind, initialOffice]);

  const categoryLink = KIND_CATEGORY_LINK[kind] ?? KIND_CATEGORY_LINK.welfare;

  /**
   * "부산교육청의 운영지침" 처럼 고정해 쓰지 않는다 — 목록에 다른 교육청·전국 자료가 섞이면
   *  그 사실을 함께 밝힌다(2026-12-04 라이브: 부산을 골라도 전북·경기·충북 자료가 부산 자료로 보였다).
   */
  const officeCount = items.filter((item) => item.origin === "office").length;
  const otherCount = items.length - officeCount;
  const officeName = shownOffice ? `${shownOffice}교육청` : "전국";
  const intro =
    items.length === 0
      ? `${officeName}의 운영지침·안내 자료를 찾고 있어요.`
      : otherCount === 0
        ? `${officeName}의 운영지침·안내 자료예요. 계산 결과를 원문으로 확인해 보세요.`
        : officeCount === 0
          ? `${officeName} 자료는 아직 없어서, 다른 교육청·전국 참고 자료 ${otherCount}건을 보여 드려요.`
          : `${officeName} 자료 ${officeCount}건과 다른 교육청·전국 참고 자료 ${otherCount}건이에요. 원문 확인에 함께 쓰세요.`;

  const originLabel = (item: CalcRelatedItem): string | null => {
    if (item.origin === "office") return shownOffice ? `${shownOffice} 자료` : "내 교육청 자료";
    if (item.origin === "national") return "전국 공통";
    if (item.origin === "other") return "다른 교육청 참고";
    return null; // 예전 응답(origin 없음) — 배지 없이 지역명만
  };

  return (
    <Card elevation="low" padding={5}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Heading level={2}>내 교육청 복지·복무 자료</Heading>
        {!officeLocked && (
          <label className="flex items-center gap-2 text-[13px] text-[var(--text-subtle)]">
            교육청
            <select
              value={picked}
              onChange={(event) => setPicked(event.target.value)}
              className="rounded-lg border border-[var(--border-strong)] bg-[var(--bg)] px-2 py-1.5 text-[13px] text-[var(--text)]"
            >
              <option value="">전체</option>
              {SIDO_LIST.map((sido) => (
                <option key={sido} value={sido}>{sido}</option>
              ))}
            </select>
          </label>
        )}
      </div>
      <p className="mt-1 text-[13px] leading-relaxed text-[var(--text-subtle)]">{intro}</p>

      {items.length === 0 ? (
        <p className="mt-3 text-sm text-[var(--text-muted)]">
          {loading ? "자료를 찾는 중이에요." : `${shownOffice || "전국"} 자료가 아직 없어요. 분야별 자료에서 다른 교육청 자료를 볼 수 있어요.`}
        </p>
      ) : (
        <ul className={`mt-3 divide-y divide-[var(--border)] ${loading ? "opacity-60" : ""}`}>
          {items.map((item) => (
            <li key={item.slug} className="py-2.5">
              <Link
                href={`/post/${encodeURIComponent(item.slug)}`}
                className="text-[14.5px] font-medium leading-snug text-[var(--accent-dark)] underline underline-offset-2"
              >
                {item.name}
              </Link>
              <p className="mt-0.5 text-[12.5px] text-[var(--text-subtle)]">
                {[originLabel(item), item.region, item.category].filter(Boolean).join(" · ")}
              </p>
            </li>
          ))}
        </ul>
      )}

      <p className="mt-3 text-[13px]">
        <Link href={categoryLink.href} className="text-[var(--accent-dark)] underline underline-offset-2">
          {categoryLink.label} →
        </Link>
        <span className="mx-2 text-[var(--text-subtle)]">·</span>
        <Link href="/community" className="text-[var(--text-subtle)] underline underline-offset-2">
          실무 팁 게시판
        </Link>
      </p>
    </Card>
  );
}
