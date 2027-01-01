/**
 * 시즌 타임라인 계산 — data/season-events.ts 의 일정을 "이번 달/다음 달/연간"으로 펼친다.
 *
 * 지키는 것
 *  - 날짜가 없는 일정(보수 지급일 등)에 날짜를 지어내지 않는다. `day: null` 로 두고 "1월 중"으로 보여 준다.
 *  - 설날·추석(음력)은 양력 날짜로 바꾸지 않는다 — `lunar: true` 로 표시하고 화면이 따로 안내한다.
 *  - 지난 날짜는 "지남"으로 표시할 뿐 목록에서 지우지 않는다(올해 일정을 한눈에 보는 화면이므로).
 *
 * 이 파일은 data/season-events.ts 만 임포트한다(tests/season-events.test.cjs 가 그대로 실행한다).
 */
import type { SeasonEvent } from "../data/season-events";

export interface SeasonEntry {
  event: SeasonEvent;
  /** 월 (1~12). 음력·연중 일정은 null */
  month: number | null;
  /** 일. 날짜가 원문에 없으면 null */
  day: number | null;
  /** 음력 기준(설날·추석) — 양력 날짜를 만들지 않는다 */
  lunar: boolean;
  /** 연중 상시 */
  yearRound: boolean;
}

/**
 * 'YYYY-MM-DD' 오늘 문자열에서 월·일을 그대로 읽는다.
 *
 * 2027-01-01 점검: /timeline 의 TimelineBoard 가 `new Date(`${today}T00:00:00+09:00`)` 뒤 로컬 TZ 의
 * getMonth()/getDate() 를 썼다. 빌드 러너(UTC)에서는 2027-01-01 00:00~09:00 KST 가 아직 2026-12-31 이라
 * 서버 HTML 은 "12월 — 이번 달", KST 브라우저는 "1월 — 이번 달" 을 그려 하이드레이션 #418 이 났다.
 * 날짜 문자열의 월·일을 바로 읽어 서버·브라우저 시간대와 무관하게 같은 값을 쓴다.
 */
export function monthDayOf(today: string): { month: number; day: number } | null {
  const m = /^(\d{4})-(\d{1,2})-(\d{1,2})/.exec(today);
  if (!m) return null;
  const month = Number(m[2]);
  const day = Number(m[3]);
  if (month < 1 || month > 12 || day < 1 || day > 31) return null;
  return { month, day };
}

/** 일정 하나를 12개월 달력 위의 항목으로 편다 (음력·연중은 month null) */
export function expand(event: SeasonEvent): SeasonEntry[] {
  const t = event.timing;
  switch (t.kind) {
    case "monthly":
      return Array.from({ length: 12 }, (_, i) => ({ event, month: i + 1, day: t.day ?? null, lunar: false, yearRound: false }));
    case "fixed":
      return [{ event, month: t.month, day: t.day ?? null, lunar: false, yearRound: false }];
    case "month-range":
      return Array.from({ length: Math.max(0, t.to - t.from + 1) }, (_, i) => ({
        event,
        month: t.from + i,
        day: null,
        lunar: false,
        yearRound: false,
      }));
    case "lunar":
      return [{ event, month: null, day: null, lunar: true, yearRound: false }];
    case "year-round":
      return [{ event, month: null, day: null, lunar: false, yearRound: true }];
    case "office-specific":
      // 교육청별 일정은 아직 양력 날짜를 데이터로 갖지 않는다 — note 에 원문 날짜가 적혀 있다
      return [{ event, month: null, day: null, lunar: false, yearRound: true }];
    default:
      return [];
  }
}

/** 그 달의 일정 — 날짜가 있는 것 먼저(1일→말일), 그다음 날짜 없는 것 */
export function eventsInMonth(events: SeasonEvent[], month: number): SeasonEntry[] {
  return events
    .flatMap(expand)
    .filter((entry) => entry.month === month)
    .sort((a, b) => (a.day ?? 99) - (b.day ?? 99) || a.event.title.localeCompare(b.event.title, "ko"));
}

/** 이번 달·다음 달에 걸리는 음력·연중 일정까지 한 번에 (달력에 놓을 수 없는 것) */
export function floatingEvents(events: SeasonEvent[]): SeasonEntry[] {
  return events.flatMap(expand).filter((entry) => entry.lunar || entry.yearRound);
}

/** "1월 1일" / "1월 중" / "음력 설날" / "연중" — 날짜를 지어내지 않는 표기 */
export function whenLabel(entry: SeasonEntry): string {
  if (entry.lunar) return `음력 ${entry.event.timing.kind === "lunar" ? entry.event.timing.name : ""}`.trim();
  if (entry.yearRound) return entry.event.timing.kind === "office-specific" ? "교육청 안내 확인" : "연중";
  if (entry.month === null) return "일정 확인";
  return entry.day === null ? `${entry.month}월 중` : `${entry.month}월 ${entry.day}일`;
}

/**
 * 오늘 이후 다가오는 날짜 있는 일정 — 홈 "이번 주" 칸과 "이번 달 챙길 것" 위젯.
 * 이번 달에 남은 것이 없으면 다음 달 일정이 이어진다(연말에 빈 칸이 되지 않게).
 * 음력·연중 일정은 날짜가 없어 여기 넣지 않는다.
 *
 * 같은 일정이 여러 달에 걸쳐 있는 경우(호봉 정기승급은 매월 1일)는 **가장 가까운 한 번만** 남긴다.
 * 2026-12-02 확인: 1월 1일·2월 1일·3월 1일이 홈 카드를 세 줄로 채워 실제 마감 공고가 가려졌다.
 */
export function upcoming(
  events: SeasonEvent[],
  today: string,
  limit = 3,
): { entry: SeasonEntry; days: number; date: string }[] {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(today)) return [];
  const [ty, tm, td] = today.split("-").map(Number);
  const base = Date.UTC(ty, tm - 1, td);
  const items: { entry: SeasonEntry; date: number; title: string }[] = [];
  events
    .flatMap(expand)
    .filter((entry) => entry.month !== null && entry.day !== null)
    .forEach((entry) => {
      let date = Date.UTC(ty, (entry.month as number) - 1, entry.day as number);
      if (date < base) date = Date.UTC(ty + 1, (entry.month as number) - 1, entry.day as number);
      items.push({ entry, date, title: entry.event.title });
    });
  items.sort((a, b) => a.date - b.date);
  const seen = new Set<string>();
  const picked = items.filter(({ title }) => {
    if (seen.has(title)) return false;
    seen.add(title);
    return true;
  });
  return picked.slice(0, limit).map(({ entry, date }) => ({
    entry,
    days: Math.round((date - base) / 864e5),
    date: new Date(date).toISOString().slice(0, 10),
  }));
}
