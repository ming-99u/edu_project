/**
 * 학기·시즌 마감 타임라인 — 근거가 확인된 공식 일정만.
 *
 * 규칙(이 파일의 타입이 강제한다)
 *  - `basis`(근거 링크)가 없는 일정은 **넣지 않는다**. 날짜를 추정해 넣으면 교직원이 그 날짜를 믿고 움직인다.
 *  - 보수 지급일처럼 기관마다 다른 값은 **날짜를 비우고** "1월 중"으로 보여 준다(추측한 20일을 쓰지 않는다).
 *  - 설날·추석은 음력이라 해마다 달라진다 → `lunar` 로 두고 화면은 "음력 기준"으로 표시한다(양력 날짜를 박지 않는다).
 *  - 교육청별 값은 `office-specific` 으로 두고, 그 교육청 자료에서 확인된 것만 넣는다.
 *
 * 확인일: 2026-11-30. 근거 링크는 부록 A(교원모아 특화기능 검토서)에서 확인한 것.
 * 이 파일은 import 가 없다(tests/season-events.test.cjs 가 그대로 실행한다).
 */

export type SeasonCategory = "수당·급여" | "맞춤형복지" | "복무·휴가" | "연수·자격" | "기간제·공무직" | "제휴·생활";

export type SeasonTiming =
  | { kind: "monthly"; day?: number }
  | { kind: "fixed"; month: number; day?: number }
  | { kind: "year-round" }
  | { kind: "lunar"; name: string }
  | { kind: "month-range"; from: number; to: number }
  | { kind: "office-specific"; office: string };

export interface SeasonEvent {
  id: string;
  title: string;
  category: SeasonCategory;
  /** "전국" | "경기" … — 교육청 자료에서만 확인된 일정은 그 교육청 */
  office: string;
  timing: SeasonTiming;
  /** 근거 — 법령·교육청 원문 (필수) */
  basis: { label: string; url: string };
  /** 확인일 YYYY-MM-DD */
  verifiedAt: string;
  note?: string;
  sourceProgramSlug?: string;
}

export const SEASON_EVENTS: SeasonEvent[] = [
  {
    id: "pay-step",
    title: "호봉 정기승급",
    category: "수당·급여",
    office: "전국",
    timing: { kind: "monthly", day: 1 },
    basis: { label: "「공무원보수규정」 제13조③ (승급기간 1년·매월 1일자 승급)", url: "https://www.law.go.kr/lsLinkCommonInfo.do?lsJoLnkSeq=1020964141" },
    verifiedAt: "2026-11-30",
    note: "승급기간이 찬 달의 1일자로 호봉이 오릅니다.",
  },
  {
    id: "regular-allowance-addon",
    title: "정근수당 가산금",
    category: "수당·급여",
    office: "전국",
    timing: { kind: "monthly" },
    basis: { label: "「공무원수당 등에 관한 규정」 제7조③", url: "https://www.law.go.kr/LSW/lsInfoR.do?ancYnChk=0&chrClsCd=010202&efYd=20261002&lsiSeq=290323" },
    verifiedAt: "2026-11-30",
    note: "매월 보수 지급일에 함께 지급됩니다(지급일은 기관 규정 확인).",
  },
  {
    id: "regular-allowance-jan",
    title: "정근수당 (전년 7~12월분)",
    category: "수당·급여",
    office: "전국",
    timing: { kind: "fixed", month: 1 },
    basis: { label: "「공무원수당 등에 관한 규정」 제7조① (1월·7월 지급)", url: "https://www.law.go.kr/LSW/lsInfoR.do?ancYnChk=0&chrClsCd=010202&efYd=20261002&lsiSeq=290323" },
    verifiedAt: "2026-11-30",
  },
  {
    id: "regular-allowance-jul",
    title: "정근수당 (1~6월분)",
    category: "수당·급여",
    office: "전국",
    timing: { kind: "fixed", month: 7 },
    basis: { label: "「공무원수당 등에 관한 규정」 제7조① (1월·7월 지급)", url: "https://www.law.go.kr/LSW/lsInfoR.do?ancYnChk=0&chrClsCd=010202&efYd=20261002&lsiSeq=290323" },
    verifiedAt: "2026-11-30",
  },
  {
    id: "holiday-pay-seollal",
    title: "명절휴가비 (설날)",
    category: "수당·급여",
    office: "전국",
    timing: { kind: "lunar", name: "설날" },
    basis: { label: "「공무원수당 등에 관한 규정」 제18조의3 (월봉급액의 60%)", url: "https://www.law.go.kr/LSW/lsLinkCommonInfo.do?chrClsCd=010202&lsJoLnkSeq=1031316755" },
    verifiedAt: "2026-11-30",
    note: "음력 1월 1일 기준 — 해마다 양력 날짜가 달라집니다.",
  },
  {
    id: "holiday-pay-chuseok",
    title: "명절휴가비 (추석)",
    category: "수당·급여",
    office: "전국",
    timing: { kind: "lunar", name: "추석" },
    basis: { label: "「공무원수당 등에 관한 규정」 제18조의3 (월봉급액의 60%)", url: "https://www.law.go.kr/LSW/lsLinkCommonInfo.do?chrClsCd=010202&lsJoLnkSeq=1031316755" },
    verifiedAt: "2026-11-30",
    note: "음력 8월 15일 기준 — 해마다 양력 날짜가 달라집니다.",
  },
  {
    id: "meal-allowance",
    title: "정액급식비",
    category: "수당·급여",
    office: "전국",
    timing: { kind: "monthly" },
    basis: { label: "「공무원수당 등에 관한 규정」 제18조 (월 16만원)", url: "https://www.law.go.kr/LSW/lsLinkCommonInfo.do?chrClsCd=010202&lsJoLnkSeq=1031316755" },
    verifiedAt: "2026-11-30",
    note: "매월 1회 지급 — 지급일은 기관 규정 확인.",
  },
  {
    id: "childcare-time-check",
    title: "육아시간 대상 확인 (만 8세 이하·36개월)",
    category: "복무·휴가",
    office: "전국",
    timing: { kind: "year-round" },
    basis: { label: "「지방공무원 복무규정」 제7조의7⑧", url: "https://govbrief.kr/scan/009916/7%EC%9D%987/" },
    verifiedAt: "2026-11-30",
    note: "자녀가 만 8세(초2)가 되기 전에 36개월 범위를 다 썼는지 확인하세요. /calculator/childcare-time",
  },
  {
    id: "leave-compensation-limit",
    title: "연가 보상 20일 상한·잔여 이월 확인",
    category: "복무·휴가",
    office: "전국",
    timing: { kind: "fixed", month: 12 },
    basis: { label: "「지방공무원 복무규정」 제7조④ (연가보상비 20일 초과 불가)", url: "https://govbrief.kr/scan/009916/7/" },
    verifiedAt: "2026-11-30",
    note: "8시간 미만 잔여분은 보상 대신 이월·저축합니다.",
  },
  {
    id: "gyeonggi-welfare-claim",
    title: "교육공무직 맞춤형복지 자율항목 청구 마감",
    category: "맞춤형복지",
    office: "경기",
    timing: { kind: "office-specific", office: "경기" },
    basis: { label: "경기도교육청교직원복지센터 2026 교육공무직 맞춤형복지 안내 (자율항목 청구 2026-12-15까지)", url: "https://gew.kr/gew/cm/cntnts/cntntsView.do?cntntsId=1607&mi=10789" },
    verifiedAt: "2026-11-30",
    note: "2026년 기준이며 미사용 점수는 이월되지 않습니다. 다른 교육청은 각 교육청 안내를 확인하세요.",
  },
];

/** 같은 카테고리 묶음 순서 — 화면 칩과 같은 순서 */
export const SEASON_CATEGORIES: SeasonCategory[] = ["수당·급여", "맞춤형복지", "복무·휴가", "연수·자격", "기간제·공무직", "제휴·생활"];
