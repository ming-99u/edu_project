"use client";

/**
 * 교직원 맞춤형복지 점수 계산기 (클라이언트).
 *
 * 계산은 브라우저에서만 한다 — 입력값(근속연수·가족 수)이 서버에 남지 않는다.
 * 산식·교육청 값은 lib/calc-welfare.ts. 확인하지 못한 교육청은 "참고값"이라고 화면에 적는다.
 */
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { Selector } from "@astryxdesign/core/Selector";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { VStack } from "@astryxdesign/core/VStack";
import { useMemo, useState } from "react";
import { useEffect, useRef } from "react";
import AdGate from "@/components/AdGate";
import CalcRelatedPrograms, { type CalcRelatedItem } from "@/components/CalcRelatedPrograms";
import { buildWelfareQuery, parseWelfareParams } from "@/lib/calc-params";
import { track } from "@/lib/track";
import {
  WELFARE_OFFICES,
  calcWelfare,
  claimDeadlineState,
  formatPoints,
  formatWon,
  type WelfareOffice,
} from "@/lib/calc-welfare";

const MONTHS = Array.from({ length: 12 }, (_, i) => ({ value: String(i + 1), label: `올해 ${i + 1}월 발령` }));

function digits(raw: string, max = 2): string {
  return raw.replace(/[^0-9]/g, "").slice(0, max);
}

export default function WelfareCalculator({
  offices = WELFARE_OFFICES,
  initialRelated = [],
}: {
  offices?: WelfareOffice[];
  /** 서버가 그려 둔 "내 교육청 자료"(기본 서울) — 교육청을 바꾸면 브라우저가 다시 받는다 */
  initialRelated?: CalcRelatedItem[];
}) {
  const [office, setOffice] = useState("서울");
  const [years, setYears] = useState("");
  const [spouse, setSpouse] = useState(false);
  const [dependents, setDependents] = useState("");
  const [children, setChildren] = useState("");
  const [hireMonth, setHireMonth] = useState("before");
  const [fixedTerm, setFixedTerm] = useState(false);
  const [contractMonths, setContractMonths] = useState("");
  const [healthCheckup, setHealthCheckup] = useState(false);
  const [optOut, setOptOut] = useState("");

  const rule = offices.find((o) => o.code === office) ?? offices[0];
  const result = useMemo(
    () =>
      calcWelfare({
        office,
        serviceYears: years === "" ? 0 : Number(years),
        spouse,
        dependents: dependents === "" ? 0 : Number(dependents),
        children: children === "" ? 0 : Number(children),
        hireMonth: hireMonth === "before" ? null : Number(hireMonth),
        fixedTerm,
        contractMonths: contractMonths === "" ? undefined : Number(contractMonths),
        healthCheckup,
        insuranceOptOutPoints: optOut === "" ? 0 : Number(optOut),
      }, offices),
    [offices, office, years, spouse, dependents, children, hireMonth, fixedTerm, contractMonths, healthCheckup, optOut],
  );

  const tracked = useRef(false);
  useEffect(() => {
    if (!tracked.current) {
      tracked.current = true;
      track("calc_submit", { calc: "welfare" });
    }
  }, []);

  // 주소 파라미터 프리필 — /calculator/welfare?office=경기&years=12&children=2 로 열면 그 값이 채워진다.
  // 서버 렌더 결과는 기본값 그대로 두고(ISR 유지) 브라우저에서 한 번만 읽는다 — hydration 불일치 없음.
  const [ready, setReady] = useState(false);
  // 청구 마감이 이미 지났는지는 **열어 본 날** 기준이다 — 배포 때 그린 HTML 의 날짜로 판단하면
  // 12월 2일이 지나도 "아직 청구할 수 있어요"가 남는다. 서버 그림은 빈 값(false)으로 두고 브라우저에서 고친다.
  const [today, setToday] = useState("");
  useEffect(() => {
    setToday(new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10));
  }, []);
  useEffect(() => {
    if (typeof window === "undefined") return;
    const p = parseWelfareParams(new URLSearchParams(window.location.search), offices.map((o) => o.code));
    if (p.office) setOffice(p.office);
    if (p.years !== undefined) setYears(String(p.years));
    if (p.spouse !== undefined) setSpouse(p.spouse);
    if (p.dependents !== undefined) setDependents(String(p.dependents));
    if (p.children !== undefined) setChildren(String(p.children));
    if (p.hireMonth !== undefined) setHireMonth(p.hireMonth === null ? "before" : String(p.hireMonth));
    if (p.fixedTerm !== undefined) setFixedTerm(p.fixedTerm);
    if (p.contractMonths !== undefined) setContractMonths(String(p.contractMonths));
    if (p.healthCheckup !== undefined) setHealthCheckup(p.healthCheckup);
    if (p.optOut !== undefined) setOptOut(String(p.optOut));
    setReady(true);
    // 처음 한 번만 — 이후 사용자 입력을 덮지 않는다
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 입력이 바뀌면 주소를 함께 고친다 — 같은 조건을 링크로 공유하고, 새로고침해도 유지된다
  useEffect(() => {
    if (!ready || typeof window === "undefined") return;
    const query = buildWelfareQuery({
      office,
      years: years === "" ? 0 : Number(years),
      spouse,
      dependents: dependents === "" ? 0 : Number(dependents),
      children: children === "" ? 0 : Number(children),
      hireMonth: hireMonth === "before" ? null : Number(hireMonth),
      fixedTerm,
      contractMonths: contractMonths === "" ? 0 : Number(contractMonths),
      healthCheckup,
      optOut: optOut === "" ? 0 : Number(optOut),
    });
    window.history.replaceState(null, "", query ? `${window.location.pathname}?${query}` : window.location.pathname);
  }, [ready, office, years, spouse, dependents, children, hireMonth, fixedTerm, contractMonths, healthCheckup, optOut]);

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <div className="mx-auto max-w-2xl px-4 py-10">
        <VStack gap={3} align="start" className="mb-6">
          <Button variant="ghost" size="sm" href="/calculator" label="계산기 목록" />
          <VStack gap={0.5}>
            <Heading level={1}>맞춤형복지 점수 계산기</Heading>
            <Text as="p" size="sm" color="secondary">
              교육청 배정 기준으로 올해 내 복지점수를 계산해요 · 1점 = 1,000원
            </Text>
          </VStack>
        </VStack>

        <Card elevation="low" padding={5}>
          <VStack gap={5}>
            <Selector
              label="소속 교육청"
              description={rule.verified ? "지침 원문에서 확인한 배정 기준이에요" : "이 교육청 배정 점수는 아직 확인하지 못했어요 — 국가 기준 참고값"}
              presentation="adaptive"
              width="100%"
              options={offices.map((o) => ({ value: o.code, label: `${o.office}${o.verified ? "" : " (참고)"}` }))}
              value={office}
              onChange={(v) => v && setOffice(v)}
            />

            <HStack gap={3} align="start">
              <TextInput
                label="근속연수"
                description="정근수당 근무연수 기준 (예: 12)"
                inputMode="numeric"
                value={years}
                onChange={(raw) => setYears(digits(raw))}
                placeholder="예: 12"
                width="100%"
              />
              <Selector
                label="발령 시기"
                description="올해 발령이면 월할로 계산해요"
                presentation="adaptive"
                width="100%"
                options={[{ value: "before", label: "올해 이전에 발령" }, ...MONTHS]}
                value={hireMonth}
                onChange={(v) => v && setHireMonth(v)}
              />
            </HStack>

            <VStack gap={2}>
              <Text as="p" size="sm" weight="semibold">부양가족</Text>
              <CheckboxInput label="배우자가 있어요" value={spouse} onChange={setSpouse} />
              <HStack gap={3} align="start">
                <TextInput
                  label="직계존속 등 부양가족"
                  description="배우자를 뺀 인원 (부모 등)"
                  inputMode="numeric"
                  value={dependents}
                  onChange={(raw) => setDependents(digits(raw))}
                  placeholder="0"
                  width="100%"
                />
                <TextInput
                  label="자녀 수"
                  description="첫째·둘째·셋째 점수가 달라요"
                  inputMode="numeric"
                  value={children}
                  onChange={(raw) => setChildren(digits(raw))}
                  placeholder="0"
                  width="100%"
                />
              </HStack>
              {rule.family && (
                <Text as="p" size="sm" color="secondary">
                  배우자 {rule.family.spouse}점 · 직계존속 1인 {rule.family.ascendant}점 · 자녀 {rule.family.child1}·{rule.family.child2}·{rule.family.child3plus}점
                  {rule.verified && ` · 배우자 포함 ${rule.family.maxDependents}인까지(자녀는 인원수와 무관)`}
                </Text>
              )}
            </VStack>

            <VStack gap={2}>
              <Text as="p" size="sm" weight="semibold">해당하는 항목</Text>
              <CheckboxInput
                label={rule.extra.health ? `올해 건강검진 배정 대상이에요 (+${rule.extra.health}점, 격년)` : "올해 건강검진 배정 대상이에요 (교육청 확인 필요)"}
                value={healthCheckup}
                onChange={setHealthCheckup}
              />
              <CheckboxInput
                label="기간제 교원·교육공무직이에요 (1년 미만 계약은 월할)"
                value={fixedTerm}
                onChange={setFixedTerm}
              />
              {fixedTerm && (
                <TextInput
                  label="계약 기간 (개월)"
                  description="1~12개월 · 비우면 연말까지로 계산"
                  inputMode="numeric"
                  value={contractMonths}
                  onChange={(raw) => setContractMonths(digits(raw))}
                  placeholder="예: 10"
                  width="100%"
                />
              )}
            </VStack>

            <VStack gap={1}>
              <TextInput
                label="단체보험 의료비보장 면제 점수"
                description="민간 실손보험이 있어 면제받으면 그 보험료만큼 자율항목으로 돌아와요. 포털 가입내역의 보험료(점)를 적어 주세요"
                inputMode="numeric"
                value={optOut}
                onChange={(raw) => setOptOut(digits(raw, 4))}
                placeholder="예: 72"
                width="100%"
              />
            </VStack>
          </VStack>
        </Card>

        {!rule.verified && (
          <div className="mt-4">
            <Banner
              status="info"
              title="이 교육청 배정 기준은 아직 확인하지 못했어요"
              description="국가 기준(기본 400·근속 10점/년·배우자 100점)으로 계산한 참고값이에요. 실제 배정 점수는 맞춤형복지포털에서 확인하세요."
            />
          </div>
        )}

        <VStack gap={3} className="mt-4">
          <Card variant="blue" padding={5}>
            <VStack gap={1}>
              <Text as="p" size="sm" color="secondary">올해 예상 복지점수</Text>
              <Text as="p" size="3xl" weight="bold" color="accent">{formatPoints(result.total)}</Text>
              <Text as="p" size="sm">
                {formatWon(result.total)} 상당 · {result.months < 12 ? `${result.months}개월분 월할 반영` : "연간 전액"}
                {result.optOut > 0 && ` · 단체보험 면제 시 +${formatPoints(result.optOut)}`}
              </Text>
              {!rule.verified && (
                <Text as="p" size="sm" color="secondary">참고값 — 소속 교육청 지침의 배정 점수를 확인하세요.</Text>
              )}
            </VStack>
          </Card>

          <Card elevation="low" padding={5}>
            <VStack gap={3}>
              <Heading level={2}>계산 내역</Heading>
              <div className="divide-y divide-[var(--border)]">
                <HStack justify="between" className="py-2">
                  <Text size="sm" color="secondary">기본복지점수</Text>
                  <Text size="sm" weight="semibold">{formatPoints(result.base)}</Text>
                </HStack>
                <HStack justify="between" className="py-2">
                  <Text size="sm" color="secondary">근속점수 ({years === "" ? 0 : Number(years)}년)</Text>
                  <Text size="sm" weight="semibold">{formatPoints(result.seniority)}</Text>
                </HStack>
                <HStack justify="between" className="py-2">
                  <Text size="sm" color="secondary">가족점수</Text>
                  <Text size="sm" weight="semibold">{formatPoints(result.family)}</Text>
                </HStack>
                {result.extraItems.map((item) => (
                  <HStack justify="between" className="py-2" key={item.label}>
                    <Text size="sm" color="secondary">{item.label}</Text>
                    <Text size="sm" weight="semibold">+{formatPoints(item.points)}</Text>
                  </HStack>
                ))}
                {result.months < 12 && (
                  <HStack justify="between" className="py-2">
                    <Text size="sm" color="secondary">월할 계산 ({result.months}/12)</Text>
                    <Text size="sm" weight="semibold">
                      {formatPoints(result.total - result.extra)} (기본·근속·가족만)
                    </Text>
                  </HStack>
                )}
                <HStack justify="between" className="py-2">
                  <Text size="sm" weight="semibold">합계</Text>
                  <Text size="sm" weight="bold">{formatPoints(result.total)}</Text>
                </HStack>
              </div>
              <Text as="p" size="sm" color="secondary">
                월할 적용: {result.prorated.join("·")}
                {result.notProrated.length > 0 && ` / 전액: ${result.notProrated.join("·")}`}
              </Text>
            </VStack>
          </Card>

          <AdGate surface="in-article" slot="calc-mid" className="ad-banner-wrap" />

          <Card variant="muted" padding={5}>
            <VStack gap={2}>
              <Heading level={2}>믿을 수 있는 범위</Heading>
              <Text as="p" size="sm">
                <a href={rule.basis.url} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 text-[var(--accent-dark)]">
                  {rule.basis.label}
                </a>
              </Text>
              <ul className="list-disc space-y-1 pl-5 text-sm text-[var(--text-muted)]">
                <li>1점 = 1,000원 · 사용하지 않은 점수는 다음 해로 이월되지 않고 현금 청구도 안 됩니다.</li>
                <li>기본·근속·가족 점수는 해마다, 교육청 예산에 따라 달라질 수 있어요.</li>
                <li>부부가 같은 교육청·학교에 있으면 같은 자녀 점수를 두 번 받을 수 없습니다.</li>
                {rule.period && <li>운영 기간: {rule.period}</li>}
                {rule.claimDeadline && (
                  <li>
                    자율항목 청구 마감: {rule.claimDeadline}
                    {claimDeadlineState(rule.claimDeadline, today).past ? (
                      // 지난 날짜 — "마감 뒤에는…"만 적으면 지금도 청구할 수 있는 줄 읽는다(2026-12-11)
                      <>
                        {" "}
                        <strong className="text-[var(--danger)]">(이미 지난 날짜)</strong> — 이번 해 청구는 끝났어요. 미청구
                        점수는 소멸했는지 소속 기관에 확인하세요.
                      </>
                    ) : (
                      " — 마감 뒤에는 쓰지 못한 점수가 사라져요."
                    )}
                  </li>
                )}
                {rule.note && <li>{rule.note}</li>}
              </ul>
              <Text as="p" size="sm" color="secondary">
                정확한 배정 점수는 맞춤형복지포털 · 학교(기관) 복지 담당자에게 확인하세요.
              </Text>
            </VStack>
          </Card>
        </VStack>

        {/* 선택한 교육청의 운영지침·안내 자료 — 결과를 원문으로 확인하는 길 */}
        <div className="mt-4">
          <CalcRelatedPrograms
            kind="welfare"
            office={office}
            officeLocked
            initialOffice="서울"
            initialItems={initialRelated}
          />
        </div>

        <div className="mt-6 text-center">
          <Button variant="ghost" label="연가 일수 계산기 →" href="/calculator/leave" />
        </div>
      </div>
    </div>
  );
}
