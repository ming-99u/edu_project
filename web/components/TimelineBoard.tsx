"use client";

/**
 * 시즌 타임라인 화면 — 분야 칩으로 거르고, 이번 달·다음 달·그 밖의 달로 나눠 보여 준다.
 *
 * 날짜는 data/season-events.ts 에 적힌 것만 쓴다(lib/season.ts). 날짜가 원문에 없는 일정은 "1월 중",
 * 음력(설날·추석)은 "음력 설날"로 표시한다 — 화면이 양력 날짜를 지어내지 않는다.
 */
import { Badge } from "@astryxdesign/core/Badge";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { ToggleButton } from "@astryxdesign/core/ToggleButton";
import { useState } from "react";
import AdGate from "@/components/AdGate";
import { SEASON_CATEGORIES, type SeasonCategory } from "@/data/season-events";
import { monthDayOf, whenLabel, type SeasonEntry } from "@/lib/season";

interface Props {
  entries: SeasonEntry[];
  /** 오늘 (YYYY-MM-DD, 한국 시간) */
  today: string;
}

const OFFICE_TONE = (office: string) => (office === "전국" ? "neutral" : "info") as "neutral" | "info";

/** 카드 한 장 — 일정명·시기·근거·비고 */
function EventCard({ entry, dday }: { entry: SeasonEntry; dday?: string | null }) {
  const { event } = entry;
  return (
    <Card elevation="low" padding={4}>
      <div className="flex flex-wrap items-center gap-2">
        {dday && <Badge variant="error" label={dday} />}
        <Badge variant={OFFICE_TONE(event.office)} label={event.office} />
        <Badge variant="neutral" label={event.category} />
      </div>
      <Heading level={3} className="mt-2 text-[16px]">{event.title}</Heading>
      <Text as="p" display="block" size="sm" className="mt-1 font-semibold">{whenLabel(entry)}</Text>
      {event.note && <Text as="p" display="block" size="sm" color="secondary" className="mt-1">{event.note}</Text>}
      <Text as="p" display="block" size="sm" color="secondary" className="mt-2">
        근거 ·{" "}
        <a href={event.basis.url} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 text-[var(--accent-dark)]">
          {event.basis.label}
        </a>
      </Text>
    </Card>
  );
}

export default function TimelineBoard({ entries, today }: Props) {
  const [category, setCategory] = useState<SeasonCategory | null>(null);
  // 오늘의 월·일은 넘겨받은 'YYYY-MM-DD' 문자열에서 읽는다 — new Date(...) 의 로컬 TZ getMonth()/getDate() 는
  // 서버(UTC 빌드)와 브라우저(KST)가 연도 경계에서 하루 어긋나 하이드레이션 #418 이 났다(2027-01-01).
  const { month: thisMonth, day } = monthDayOf(today) ?? { month: 1, day: 1 };
  const nextMonth = thisMonth === 12 ? 1 : thisMonth + 1;

  const shown = category ? entries.filter((e) => e.event.category === category) : entries;
  const inMonth = shown.filter((e) => e.month === thisMonth);
  const inNext = shown.filter((e) => e.month === nextMonth && nextMonth !== thisMonth);
  const others = shown.filter((e) => e.month !== null && e.month !== thisMonth && e.month !== nextMonth);
  const floating = shown.filter((e) => e.month === null);

  // 그 밖의 달은 1월부터 차례로
  const grouped = SEASON_CATEGORIES.length
    ? Array.from({ length: 12 }, (_, i) => i + 1)
        .filter((m) => m !== thisMonth && m !== nextMonth)
        .map((m) => ({ month: m, items: others.filter((e) => e.month === m) }))
        .filter((g) => g.items.length > 0)
    : [];

  const ddayFor = (entry: SeasonEntry): string | null => {
    if (entry.month !== thisMonth || entry.day === null) return null;
    const diff = entry.day - day;
    if (diff < 0) return "지남";
    if (diff === 0) return "오늘";
    return `D-${diff}`;
  };

  const total = inMonth.length + inNext.length + others.length + floating.length;

  return (
    <div>
      <nav aria-label="분야" className="mb-5 flex flex-wrap gap-1.5">
        <ToggleButton label="전체" size="sm" isPressed={category === null} onPressedChange={() => setCategory(null)} />
        {SEASON_CATEGORIES.map((c) => (
          <ToggleButton key={c} label={c} size="sm" isPressed={category === c} onPressedChange={() => setCategory(c)} />
        ))}
      </nav>

      {total === 0 && (
        <Card variant="muted" padding={6}>
          <Text as="p" display="block" justify="center" color="secondary">이 분야에서 확인된 일정이 아직 없어요.</Text>
        </Card>
      )}

      {inMonth.length > 0 && (
        <section aria-labelledby="this-month" className="mb-8">
          <Heading level={2} id="this-month" className="mb-3">{thisMonth}월 — 이번 달</Heading>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {inMonth.map((entry) => (
              <EventCard key={`${entry.event.id}-${entry.month}-${entry.day}`} entry={entry} dday={ddayFor(entry)} />
            ))}
          </div>
        </section>
      )}

      {inNext.length > 0 && (
        <section aria-labelledby="next-month" className="mb-8">
          <Heading level={2} id="next-month" className="mb-3">{nextMonth}월 — 다음 달</Heading>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {inNext.map((entry) => (
              <EventCard key={`${entry.event.id}-${entry.month}-${entry.day}`} entry={entry} />
            ))}
          </div>
        </section>
      )}

      {!category && <AdGate surface="grid" slot="list-feed" className="ad-banner-wrap ad-infeed mb-8" />}

      {floating.length > 0 && (
        <section aria-labelledby="floating" className="mb-8">
          <Heading level={2} id="floating" className="mb-1">날짜가 달라지는 일정</Heading>
          <Text as="p" display="block" size="sm" color="secondary" className="mb-3">
            설날·추석(음력)과 연중 상시 일정이에요. 양력 날짜는 그해 달력이나 교육청 안내에서 확인하세요.
          </Text>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {floating.map((entry) => (
              <EventCard key={`${entry.event.id}-floating`} entry={entry} />
            ))}
          </div>
        </section>
      )}

      {grouped.length > 0 && (
        <section aria-labelledby="rest">
          <Heading level={2} id="rest" className="mb-3">그 밖의 달</Heading>
          <div className="space-y-6">
            {grouped.map((g) => (
              <div key={g.month}>
                <Heading level={3} className="mb-2 text-[15px]">{g.month}월</Heading>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {g.items.map((entry) => (
                    <EventCard key={`${entry.event.id}-${entry.month}-${entry.day}`} entry={entry} />
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
