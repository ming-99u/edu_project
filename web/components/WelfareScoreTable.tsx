/**
 * 교육청별 맞춤형복지 배정 점수 표 (서버 컴포넌트).
 *
 * 비교 페이지(`/compare/welfare-score`)와 계산기 아래 기준표가 같은 표를 쓴다.
 * 값은 lib/calc-welfare.ts 의 확인된 값(서울·경기)과 국가 기준 참고값이고,
 * DB(edu_calc_rules)에 지침에서 뽑은 값이 있으면 그 값이 덮인다(lib/calc-rules.ts).
 */
import { NATIONAL_RULE, type WelfareOffice } from "@/lib/calc-welfare";

const won = (n: number) => `${n.toLocaleString("ko-KR")}점`;

function seniorityText(office: WelfareOffice): string {
  const s = office.seniority;
  if (!s) return "—";
  if (s.flatYears === 0) return `1년당 ${s.perYearAfter}점 (최대 ${won(s.max)})`;
  return `${won(s.flat)} (1~${s.flatYears}년) · 이후 1년당 ${s.perYearAfter}점 (최대 ${won(s.max)})`;
}

/** 저경력 점수 — 있으면 1~5년차 값을 그대로, 없으면 "—" */
function lowCareerText(office: WelfareOffice | undefined): string {
  const rule = office?.extra?.lowCareer;
  if (!rule) return "—";
  const values = [1, 2, 3, 4, 5].map((year) => rule[year]).filter((v): v is number => typeof v === "number");
  if (!values.length) return "—";
  const distinct = [...new Set(values)];
  if (distinct.length === 1) return `1~${values.length}년차 각 ${won(distinct[0])}`;
  return `${values.map((v) => v.toLocaleString("ko-KR")).join("·")}점 (1~${values.length}년차)`;
}

function familyText(office: WelfareOffice): string {
  const f = office.family;
  if (!f) return "—";
  return `${f.child1}·${f.child2}·${f.child3plus}점`;
}

export default function WelfareScoreTable({
  offices,
  className,
}: {
  offices: WelfareOffice[];
  className?: string;
}) {
  const seoul = offices.find((o) => o.code === "서울");
  const gyeonggi = offices.find((o) => o.code === "경기");
  const national: Pick<WelfareOffice, "base" | "seniority" | "family"> = NATIONAL_RULE;

  const rows: { label: string; cells: string[] }[] = [
    { label: "기본복지점수", cells: [seoul?.base, gyeonggi?.base, national.base].map((v) => (v ? won(v) : "—")) },
    { label: "근속점수", cells: [seoul, gyeonggi].map((o) => (o ? seniorityText(o) : "—")).concat("1년당 10점 (최대 300점)") },
    { label: "배우자", cells: [seoul?.family?.spouse, gyeonggi?.family?.spouse, national.family?.spouse].map((v) => (v ? won(v) : "—")) },
    { label: "직계존속 1인", cells: [seoul?.family?.ascendant, gyeonggi?.family?.ascendant, national.family?.ascendant].map((v) => (v ? won(v) : "—")) },
    { label: "자녀 (첫째·둘째·셋째 이상)", cells: [seoul, gyeonggi].map((o) => (o ? familyText(o) : "—")).concat(familyText({ family: national.family } as WelfareOffice)) },
    {
      label: "신규임용",
      cells: [seoul?.extra?.newHire, gyeonggi?.extra?.newHire, undefined].map((v) => (v ? won(v) : "—")),
    },
    {
      label: "저경력 (1~5년차)",
      cells: [lowCareerText(seoul), lowCareerText(gyeonggi), "—"],
    },
    { label: "건강검진 (격년)", cells: [seoul?.extra?.health, gyeonggi?.extra?.health, undefined].map((v) => (v ? won(v) : "—")) },
    { label: "운영 기간", cells: [seoul?.period ?? "—", gyeonggi?.period ?? "—", "—"] },
    { label: "자율항목 청구 마감 (2026)", cells: [seoul?.claimDeadline ?? "—", gyeonggi?.claimDeadline ?? "—", "—"] },
  ];

  const verified = offices.filter((o) => o.verified).map((o) => o.code);
  const unverified = offices.filter((o) => !o.verified).map((o) => o.code);

  return (
    <div className={className}>
      {/* 640px 표가 390px 화면에서 잘려 보여 "표가 깨졌다"고 느꼈다. 휴대폰에는 밀어 보라는 안내와
          오른쪽 페이드를 같이 둔다 — 표 자체는 스크롤된다 (2026-12-04) */}
      <p className="mb-1.5 flex items-center gap-1.5 text-[12.5px] leading-relaxed text-[var(--text-subtle)] sm:hidden">
        <span aria-hidden="true">↔</span> 표를 좌우로 밀면 교육청별 점수를 나란히 볼 수 있어요
      </p>
      <div className="relative">
      <div className="overflow-x-auto rounded-xl border border-[var(--border)]">
        <table className="w-full min-w-[640px] border-collapse text-left text-[13.5px] leading-relaxed">
          <caption className="sr-only">서울·경기교육청 2026년 맞춤형복지 배정 점수와 국가 기준 비교</caption>
          <thead>
            <tr className="bg-[var(--surface-subtle)]">
              <th scope="col" className="w-36 border-b border-[var(--border)] px-3 py-2.5 font-semibold text-[var(--text)]">항목</th>
              <th scope="col" className="border-b border-[var(--border)] px-3 py-2.5 font-semibold text-[var(--text)]">서울교육청 (2026 지침)</th>
              <th scope="col" className="border-b border-[var(--border)] px-3 py-2.5 font-semibold text-[var(--text)]">경기교육청 (2026 지침)</th>
              <th scope="col" className="border-b border-[var(--border)] px-3 py-2.5 font-semibold text-[var(--text-muted)]">국가 기준 (참고)</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.label} className="align-top">
                <th scope="row" className="border-b border-[var(--border)] px-3 py-2.5 font-medium text-[var(--text)]">{row.label}</th>
                {row.cells.map((cell, i) => (
                  <td key={i} className={`border-b border-[var(--border)] px-3 py-2.5 ${i === 2 ? "text-[var(--text-muted)]" : "text-[var(--text)]"}`}>
                    {cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 right-0 w-10 rounded-r-xl sm:hidden" style={{ background: "linear-gradient(to left, var(--bg), transparent)" }} />
      </div>
      <p className="mt-2 text-[12.5px] leading-relaxed text-[var(--text-subtle)]">
        표는 서울·경기를 예로 든 것이고, 지침 원문에서 확인한 교육청은 {verified.join("·")}입니다. 국가 기준은
        인사혁신처 「맞춤형 복지제도」 구조의 참고값이며, 나머지 {unverified.length}개 교육청({unverified.join("·")})
        은 아직 지침 표를 확인하지 못해 이 참고값으로 계산합니다. 1점 = 1,000원.
      </p>
    </div>
  );
}
