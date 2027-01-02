"use client";

import { Heading } from "@astryxdesign/core/Heading";
import { Selector } from "@astryxdesign/core/Selector";
import { TextInput } from "@astryxdesign/core/TextInput";
import { TabList, Tab } from "@astryxdesign/core/TabList";
import { Button } from "@astryxdesign/core/Button";
import { Banner } from "@astryxdesign/core/Banner";
import { Card } from "@astryxdesign/core/Card";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import Link from "next/link";
import { useEffect, useRef, useState, Fragment } from "react";
import { useSession } from "next-auth/react";
import { useRouter } from "next/navigation";
import { useUrlParams } from "./useUrlParams";
import ProgramCard from "@/components/ProgramCard";
import RegionMap from "@/components/RegionMap";
import CategoryIcon from "@/components/CategoryIcon";
import { AUDIENCES, audienceByKey, categoryLabel } from "@/lib/constants";
import { educationOffice, normalizeSido, NATIONWIDE, SIDO_LIST } from "@/lib/regions";
import AdGate from "@/components/AdGate";
import { LIST_AD_AFTER } from "@/lib/ad-policy";
import { CATEGORY_PAGES } from "@/lib/site";
import { homeFilterKey, HOME_PAGE_SIZE } from "@/lib/home-filter";
import { visibleCategoryTabs } from "@/lib/category-tabs";
import { nextYearInfo } from "@/lib/next-year";
import { scrollToElementTop } from "@/lib/scroll";
import type { ProgramStats } from "@/lib/stats";

type Program = React.ComponentProps<typeof ProgramCard>["data"];

/** 서버에서 미리 그린 첫 목록 — key 가 지금 조건과 같으면 다시 불러오지 않는다 */
export interface HomeInitial {
  key: string;
  records: Program[];
  next?: string;
  stats: ProgramStats | null;
  /** 최근 7일 새 자료·7일 안 마감 건수 + 먼저 보여 줄 항목 — 첫 화면 오른쪽 "이번 주" 칸 */
  week?: {
    fresh: number;
    closing: number;
    /** 마감 임박 공고 → 새로 올라온 자료 순서 (최대 3건) */
    urgent?: { kind: "closing" | "new"; title: string; when: string; href: string }[];
  } | null;
  /** 가장 가까운 시즌 일정 1건 — 근거가 확인된 일정(data/season-events.ts) */
  month?: { title: string; when: string; dday: string }[];
  /** 수집이 막힌 출처가 있을 때 홈에 보여 줄 한 줄 (2027-01-02) */
  limitedNotice?: string | null;
}

/** 지역 저장 키 — 교원모아는 시·도교육청 단위만 고른다 */
const REGION_KEY = "gyowon.browse.region";

export default function HomeClient({ initial }: { initial?: HomeInitial }) {
  const { status } = useSession();
  const router = useRouter();
  // 주소 조건은 브라우저에서만 읽는다 — useSearchParams 는 정적 페이지의 HTML 에서 목록을 떼어 낸다 (app/useUrlParams.ts)
  const [params, setParams] = useUrlParams();
  const qs = params.toString();
  const [defaultRegion, setDefaultRegion] = useState("");
  const [ready, setReady] = useState(false);
  const [mapOpen, setMapOpen] = useState(false);
  const [records, setRecords] = useState<Program[]>(initial?.records ?? []);
  const [loading, setLoading] = useState(!initial);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [next, setNext] = useState<string | undefined>(initial?.next);
  const initialUsed = useRef(!initial);
  const [search, setSearch] = useState(params.get("q") || "");
  const [stats, setStats] = useState<ProgramStats | null>(initial?.stats ?? null);
  // 검색을 실행하면 결과 영역으로 내려간다 (주소만 바뀌고 첫 화면 그대로라 "검색이 안 된 것처럼" 보이던 문제)
  const scrollToResults = useRef(false);
  const resultsRef = useRef<HTMLDivElement>(null);
  const explicitRegion = params.has("region") || params.get("all") === "1";
  const region = explicitRegion ? normalizeSido(params.get("region") || "") || "" : defaultRegion;
  const category = params.get("cat") || "전체";
  const query = params.get("q") || "";
  const sort = params.get("sort") || "deadline";
  const offset = String(Math.max(0, parseInt(params.get("offset") || "0", 10) || 0));
  // 대상 필터 — 홈 맨 위의 교원 / 기간제교원 / 교육공무직 / 행정직
  const audience = audienceByKey(params.get("aud"))?.key || "";

  useEffect(() => { setSearch(query); }, [query]);
  // 지도·지역 선택에 보여줄 지역별 자료 수 — 서버가 미리 준 값이 없을 때만 불러온다 (5분 캐시)
  useEffect(() => {
    if (stats) return;
    fetch("/api/stats").then(r => r.ok ? r.json() : null).then(d => { if (d && !d.error) setStats(d); }).catch(() => {});
  // eslint-disable-next-line react-hooks/exhaustive-deps -- 처음 한 번만
  }, []);
  const regionCounts = stats ? (category === "전체" ? stats.byRegion : stats.byRegionByCategory[category] || {}) : undefined;
  const categoryTotal = stats ? (category === "전체" ? stats.total : stats.byCategory[category] || 0) : 0;
  const nationwideCount = regionCounts ? Math.max(0, Object.entries(regionCounts).filter(([k]) => normalizeSido(k) === NATIONWIDE).reduce((a, [, b]) => a + b, 0)) : 0;

  useEffect(() => {
    if (status === "loading") return;
    let cancelled = false;
    setReady(false);
    (async () => {
      let saved = "";
      try {
        // 로그인했든 아니든 "내 지역"은 브라우저에 둔다 — 회원 조건 저장 기능은 두지 않는다
        const local = JSON.parse(localStorage.getItem(REGION_KEY) || "null");
        if (local) saved = normalizeSido(local.region || "") || "";
      } catch { /* 저장된 지역이 없어도 목록은 뜬다 */ }
      if (!cancelled) { setDefaultRegion(saved); setReady(true); if (saved) setMapOpen(false); }
    })();
    return () => { cancelled = true; };
  }, [status]);

  useEffect(() => {
    // 저장된 지역을 읽는 동안에는 서버가 그린 첫 목록을 그대로 보여준다
    if (!ready && !explicitRegion) return;
    const filter = homeFilterKey({ category, query, sort, region, offset, audience });
    if (!initialUsed.current) {
      initialUsed.current = true;
      if (initial && filter === initial.key) return;   // 서버 목록과 같은 조건 → 다시 불러오지 않음
    }
    const controller = new AbortController();
    setLoading(true); setError(""); setRecords([]); setNext(undefined);
    fetch(`/api/programs?${filter}`, { signal: controller.signal })
      .then(async res => {
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || "load");
        return data;
      })
      .then(data => {
        setRecords(data.records || []); setNext(data.offset);
        if (scrollToResults.current) { scrollToResults.current = false; requestAnimationFrame(() => scrollToElementTop(resultsRef.current)); }
      })
      .catch(err => { if (err.name !== "AbortError") setError(err.message || "자료를 불러오지 못했어요. 잠시 후 다시 시도해 주세요."); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  // eslint-disable-next-line react-hooks/exhaustive-deps -- initial 은 처음 한 번만 쓴다
  }, [ready, explicitRegion, region, category, query, sort, offset, audience, retry]);

  function update(values: Record<string, string>, opts?: { scroll?: boolean }) {
    // 목록 위로 올라가야 하는 이동(검색·페이지)은 결과를 기다리지 않고 바로 움직인다
    if (opts?.scroll) {
      scrollToResults.current = true;
      requestAnimationFrame(() => scrollToElementTop(resultsRef.current));
    }
    const p = new URLSearchParams(qs);
    p.delete("offset");
    Object.entries(values).forEach(([k, v]) => v ? p.set(k, v) : p.delete(k));
    // router.push 는 popstate 를 쏘지 않는다 — 바뀐 주소를 바로 알려 다시 불러오게 한다
    setParams(p.toString());
    router.push(`/?${p.toString()}`, { scroll: false });
  }
  function selectRegion(value: string) {
    update({ region: value, all: "1" });
    try { localStorage.setItem(REGION_KEY, JSON.stringify({ region: value })); } catch { /* optional */ }
    setMapOpen(false);
  }

  const regionName = region ? educationOffice(region) : "전국";
  // 머리말 건수 — 분야 전체 건수(stats)는 대상 필터를 모른다. 대상으로 걸렀을 때는 지금 목록의 건수를 쓴다.
  // (`?aud=contract` 카드 6건인데 머리말은 "자료 29건" 이던 문제, 2026-12-05)
  const resultCount = loading ? null : audience ? `${records.length}${next ? "+" : ""}` : !region && stats ? String(categoryTotal) : null;
  return <div className="home-shell">
    <section className="home-hero">
      <div className="hero-copy">
        <Heading level={1}>교직원 혜택,<br />교육청마다 다른 것까지.</Heading>
        <p>{stats ? <>지금 볼 수 있는 교육청·교직원 복지·복무 자료 <strong>{stats.total}건</strong>을 한곳에 모았어요.</> : "교육청마다 흩어진 교직원 복지·복무 자료를 한곳에 모았어요."}</p>
        {initial?.limitedNotice && (
          <p className="mt-2 text-[13px] text-[var(--text-subtle)]">{initial.limitedNotice}</p>
        )}
        <form className="mt-6 flex items-center gap-2" onSubmit={e => {
          e.preventDefault();
          const q = search.trim();
          if (q === query) { scrollToElementTop(resultsRef.current); return; }
          update({ q }, {scroll: true});
        }}>
          <TextInput label="자료 검색" isLabelHidden type="search" size="lg" startIcon="search" width="100%" value={search} onChange={setSearch} placeholder="복지점수·육아휴직·정근수당 검색" enterKeyHint="search" />
          <Button type="submit" variant="primary" size="lg" label="검색" className="shrink-0" />
        </form>
        {query && !loading && !error && (
          <p className="search-result-hint" aria-live="polite">
            ‘{query}’ 검색 결과 <strong>{records.length}{next ? "+" : ""}건</strong>
            {records.length > 0
              ? <Button variant="ghost" size="sm" label="결과 보기 ↓" className="shrink-0" onClick={() => scrollToElementTop(resultsRef.current)} />
              : <Button variant="ghost" size="sm" label="검색어 지우기" className="shrink-0" onClick={() => update({ q: "" })} />}
          </p>
        )}
      </div>
      {/* 그림 대신 실제 숫자 — 올 때마다 달라지는 칸 */}
      <aside className="hero-week" aria-label="이번 주 소식">
        <Heading level={2}>이번 주</Heading>
        {initial?.week ? (
          <dl>
            <div><dt>새로 올라온 자료</dt><dd>{initial.week.fresh}건</dd></div>
            <div><dt>7일 안에 마감</dt><dd className={initial.week.closing ? "is-soon" : undefined}>{initial.week.closing}건</dd></div>
          </dl>
        ) : <p>새로 올라온 자료와 신청 기한이 가까운 자료를 모아 봤어요.</p>}
        {initial?.week?.urgent && initial.week.urgent.length > 0 && (
          // 제목이 길면 nowrap(truncate)이라 폭을 밀어냈다 — 390px 에서 문서 폭이 571px 로 벌어져
          // 오른쪽이 잘리고 하단 메뉴까지 밀렸다. 목록이 flex 아이템이라 min-w-0·w-full 로 폭을 묶어 준다 (2026-12-04)
          <ul className="mt-3 w-full min-w-0 space-y-1.5">
            {initial.week.urgent.map((u) => (
              <li key={`${u.kind}-${u.href}`} className="flex min-w-0 items-start justify-between gap-2 text-[13px]">
                <Link href={u.href} className="min-w-0 flex-1 truncate text-[var(--text)] underline-offset-2 hover:underline">{u.title}</Link>
                <span className={u.kind === "closing" ? "shrink-0 font-semibold text-[var(--danger)]" : "shrink-0 font-semibold text-[var(--text-subtle)]"}>{u.when}</span>
              </li>
            ))}
          </ul>
        )}
        <Link href="/latest" className="week-link"><span>이번 주 목록 </span>보기</Link>
        <Link href="/open" className="week-open">지금 볼 수 있는 자료 전체 →</Link>
        {initial?.month && initial.month.length > 0 && (
          <div className="mt-4 border-t border-[var(--border)] pt-3">
            <Link href="/timeline" className="text-[13px] font-semibold text-[var(--accent-dark)] underline-offset-2 hover:underline">
              시즌 일정 →
            </Link>
            {initial.month.slice(0, 1).map((m) => (
              <p key={`${m.title}-${m.when}`} className="mt-2 flex items-start justify-between gap-2 text-[13px]">
                <span className="min-w-0 text-[var(--text-muted)]">{m.title}</span>
                <span className="shrink-0 font-semibold text-[var(--text-subtle)]">{m.when} · {m.dday}</span>
              </p>
            ))}
          </div>
        )}
      </aside>
    </section>

    {/* 대상 필터 — 홈 맨 위. "내가 기간제인데"로 시작하는 사람이 목록까지 내려가지 않아도 되게 (2026-12-04) */}
    <section className="audience-bar" aria-label="대상으로 찾기">
      <span className="audience-bar-label">누구를 위한 자료인가요?</span>
      <div className="audience-chips">
        <button
          type="button"
          onClick={() => update({ aud: "" })}
          aria-pressed={!audience}
          className={`audience-chip${!audience ? " is-active" : ""}`}
        >전체</button>
        {AUDIENCES.map((a) => (
          <button
            key={a.key}
            type="button"
            onClick={() => update({ aud: a.key })}
            aria-pressed={audience === a.key}
            className={`audience-chip${audience === a.key ? " is-active" : ""}`}
          >{a.label}</button>
        ))}
      </div>
      <p className="audience-note">
        {audienceByKey(audience)
          ? `${audienceByKey(audience)!.label} 자료만 보여 드려요. 교육청·분야를 함께 고를 수 있어요.`
          : "고르면 그 대상 자료만 먼저 보여 드려요. 교육청·분야와 같이 고를 수 있어요."}
      </p>
    </section>

    {/* 바로 쓰는 도구 — 자주 찾는 타임라인·계산기·비교표를 목록보다 위로 (2026-12-04) */}
    <section className="home-pathways home-tools" aria-labelledby="home-tools">
      <div className="section-heading"><div><Heading level={2} id="home-tools">바로 쓰는 도구</Heading></div><Link href="/calculator">계산기 전체 →</Link></div>
      <div className="pathway-links">
        <Link href="/timeline"><span className="pathway-symbol">▤</span><div><Heading level={3}>시즌 타임라인</Heading><p>호봉 승급·성과급·연가 소멸처럼 달마다 오는 일정을 한 줄로 봐요.</p></div><span>↗</span></Link>
        <Link href="/calculator/welfare"><span className="pathway-symbol">✓</span><div><Heading level={3}>내 복지점수 계산</Heading><p>교육청·근속·가족 수를 넣으면 올해 배정 점수를 바로 계산해요.</p></div><span>↗</span></Link>
        <Link href="/compare/welfare-score"><span className="pathway-symbol">☷</span><div><Heading level={3}>교육청 비교표</Heading><p>같은 조건이라도 교육청마다 다른 배점·기준을 나란히 봐요.</p></div><span>↗</span></Link>
        <Link href="/next-year"><span className="pathway-symbol">📅</span><div><Heading level={3}>{nextYearInfo().year}년 달라지는 점</Heading><p>맞춤형복지 점수·호봉·임금협약 — 확정된 일정과 발표 예정을 구분해 모았어요.</p></div><span>↗</span></Link>
      </div>
    </section>

    {/* 휴대폰에서는 6칸 그리드의 마지막 칩('기간제·공무직')이 화면 밖으로 잘렸다 —
        가로로 밀어 보는 띠로 바꾸고, 오른쪽 끝에 옅은 페이드로 "더 있다"를 알린다 (2026-12-04) */}
    <div className="quick-categories-wrap">
      <section className="quick-categories" aria-label="교직원 혜택 분야">
        {/* 0건 분야는 숨긴다 — 눌러도 빈 화면이라 방문자가 헛걸음한다(2026-12-07).
            통계를 아직 못 읽었으면(stats 없음) 예전처럼 분야를 모두 보여 준다. */}
        {CATEGORY_PAGES.filter((c) => !stats || (stats.byCategory[c.category] ?? 0) > 0).map((c, i) => { const n = stats ? (stats.byCategory[c.category] ?? 0) : null; return <Link key={c.slug} href={`/category/${c.slug}`} className={n === 0 ? "is-empty" : undefined} aria-label={n !== null ? `${c.label} ${n}건` : c.label}>
          <span className={`category-tile tile-${i}`}><CategoryIcon name={c.category} className="h-6 w-6" /></span><span>{c.label}{n !== null && <small className="category-count">{n}</small>}</span>
        </Link>; })}
      </section>
    </div>

    <section className="explore-section" id="explore">
      <div className="section-heading"><div><Heading level={2}>어느 교육청 자료를 찾으세요?</Heading></div></div>
      <div className="explore-grid">
        <aside className="region-panel">
          <div className="region-panel-heading"><Heading level={3}>교육청으로 찾기</Heading><Button variant="ghost" size="sm" label="전국" className="shrink-0" onClick={() => selectRegion("")} /></div>
          <p>지도를 누르면 그 시·도교육청 자료를 먼저 보여 드려요.</p>
          <div className="region-selects"><Selector label="시·도교육청 선택" isLabelHidden presentation="adaptive" width="100%" options={[{ value: "__all", label: "전국" }, ...SIDO_LIST.map(r => ({ value: r, label: `${educationOffice(r)}${regionCounts ? ` (${regionCounts[r] ?? 0})` : ""}` }))]} value={region || "__all"} onChange={v => selectRegion(!v || v === "__all" ? "" : v)} /></div>
          <Button variant="ghost" className="mobile-map-toggle" aria-expanded={mapOpen} aria-controls="region-map-panel" onClick={() => setMapOpen(!mapOpen)} label={mapOpen ? "지도 접기 −" : "지도에서 고르기 +"} />
          <div id="region-map-panel" className={`map-container ${mapOpen ? "map-open" : ""}`}><RegionMap selected={region} onSelect={selectRegion} counts={regionCounts} countsLoading={!stats}/></div>
          <div className="region-note"><span>⌖</span><div><strong>{region ? regionName : "어디에 있든, 놓치지 않게"}</strong><p>{region ? "전국 공통 자료도 함께 보여드려요." : "교육청을 고르면 전국 공통 자료도 함께 찾아요."}{regionCounts && nationwideCount > 0 && <> 지도 숫자는 그 교육청 자료이고, 전국 공통 {nationwideCount}건은 어느 교육청에서나 함께 보여요.</>}</p></div></div>
          <Link href="/latest" className="save-region-link">새로 올라온 자료 보기 <span>→</span></Link>
        </aside>
        <div className="results-panel">
          {/* 분야 탭 — 0건 분야는 뺀다. 통계를 아직 못 읽었으면(stats 없음) 예전처럼 모두 보여 준다(lib/category-tabs.ts) */}
          <TabList value={category} onChange={v => update({ cat: v === "전체" ? "" : v })} hasDivider>{visibleCategoryTabs(stats?.byCategory, category).map(c => <Tab key={c.name} value={c.name} label={categoryLabel(c.name)} />)}</TabList>
          <div ref={resultsRef} className="results-toolbar" style={{ scrollMarginTop: 80 }}><div><strong>{regionName}{audienceByKey(audience) ? ` · ${audienceByKey(audience)!.label}` : ""}</strong><span>{query ? `‘${query}’ 검색 결과` : `자료${resultCount ? ` ${resultCount}건` : ""}`}</span>{region && !query && <small>{regionCounts ? `교육청 자료 ${regionCounts[region] ?? 0}건 먼저, 전국 공통 ${nationwideCount}건 포함` : "교육청 자료 먼저, 전국 공통 포함"}</small>}</div><Selector label="정렬 방식" isLabelHidden variant="ghost" size="sm" presentation="adaptive" options={[{ value: "deadline", label: "마감임박순" }, { value: "latest", label: "최신순" }, { value: "views", label: "인기순(조회순)" }]} value={sort} onChange={v => v && update({ sort: v })} /></div>
          <div aria-live="polite" aria-busy={loading}>
            {loading ? <div className="program-grid">{/* 한 쪽과 같은 수만큼 자리만 잡아 둔다 — 페이지를 넘기거나 뒤로 올 때 화면이 위로 튄다 */}{Array.from({ length: HOME_PAGE_SIZE }, (_, i) => <div className="program-skeleton" key={i}><i/><i/><i/><i/></div>)}</div> : error ? <Banner status="error" title="잠시 연결이 어려워요" description={error} endContent={<Button label="다시 불러오기" variant="secondary" className="shrink-0" onClick={() => setRetry(v => v + 1)} />} /> : records.length ? <div className="program-grid">{records.map((r, i) => <Fragment key={r.id}><ProgramCard data={r}/>{LIST_AD_AFTER.has(i) && i + 1 < records.length && records.length > 4 && <div className="col-span-full"><AdGate surface="grid" slot="list-feed" className="ad-banner-wrap ad-infeed"/></div>}</Fragment>)}</div> : <Card padding={8}><EmptyState headingLevel={3} title="조건에 맞는 자료가 아직 없어요" description={query ? `‘${query}’ 관련 자료는 아직 없어요. 다른 낱말로 찾아보세요.` : "검색어를 바꾸거나 교육청·분야를 넓혀보세요."} actions={<div className="flex flex-wrap justify-center gap-2"><Button label="전체 자료 보기" variant="secondary" onClick={() => update({ region: "", all: "1", cat: "", q: "" })} /></div>} /></Card>}
          </div>
          {!loading && !error && (offset !== "0" || next) && <div className="results-pagination"><Button label="← 이전" className="shrink-0" isDisabled={offset === "0"} onClick={() => update({ offset: String(Math.max(0, Number(offset) - HOME_PAGE_SIZE)) }, {scroll: true})} /><span>{Math.floor(Number(offset || 0) / HOME_PAGE_SIZE) + 1} 페이지</span><Button label="다음 →" className="shrink-0" isDisabled={!next} onClick={() => update({ offset: next || "" }, {scroll: true})} /></div>}
        </div>
      </div>
    </section>

    {/* 자주 찾는 분야 — 첫 화면에서 한 번 더 이어 준다 */}
    <section className="home-pathways">
      <div className="section-heading"><div><Heading level={2}>자주 찾는 것</Heading></div><Link href="/community">자료 오류 제보 →</Link></div>
      <div className="pathway-links">
        <Link href="/category/leave"><span className="pathway-symbol">☷</span><div><Heading level={3}>휴가·휴직 신청 서류</Heading><p>연가·병가·육아휴직·가족돌봄휴가의 증빙서류와 절차를 모았어요.</p></div><span>↗</span></Link>
        <Link href="/category/contract"><span className="pathway-symbol">▤</span><div><Heading level={3}>기간제·교육공무직 지침</Heading><p>복지·복무·임금 지침과 단체협약 해설을 한곳에서 찾아요.</p></div><span>↗</span></Link>
      </div>
    </section>
    {/* 게시판(/community)은 아직 글이 거의 없다 — 화면의 주 버튼으로 밀지 않고, 자료 보기와 오류 제보(text link)로 나눈다 (2026-12-04) */}
    <section className="home-alert"><div><Heading level={2}>새 자료와 마감 소식을 놓치지 마세요.</Heading><p>교육청 게시판에 올라온 새 지침과 신청 기한을 정리해 두었어요.</p></div><div className="flex flex-wrap gap-2"><Button label="새로 올라온 자료 →" href="/latest" /><Button label="지금 볼 수 있는 자료 전체 →" variant="primary" href="/open" /></div></section>
  </div>;
}
