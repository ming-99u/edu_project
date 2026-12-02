"use client";

/**
 * 육아시간 계산기 (클라이언트).
 *
 * 「지방공무원 복무규정」 제7조의7⑧ — 만 8세 이하(초2 이하) 자녀, 36개월 범위, 1일 최대 2시간.
 * 계산은 브라우저에서만 하고(자녀 생년월일이 서버에 남지 않는다) 산식은 lib/calc-childcare.ts.
 */
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { DateInput } from "@astryxdesign/core/DateInput";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { VStack } from "@astryxdesign/core/VStack";
import { useEffect, useMemo, useRef, useState } from "react";

type DateValue = React.ComponentProps<typeof DateInput>["value"];
import AdGate from "@/components/AdGate";
import { buildChildcareQuery, parseChildcareParams } from "@/lib/calc-params";
import { track } from "@/lib/track";
import { CHILDCARE_ASSUMPTIONS, CHILDCARE_BASIS, calcChildcare } from "@/lib/calc-childcare";

const fmt = (n: number) => Math.round(n).toLocaleString("ko-KR");

export default function ChildcareTimeCalculator({ today }: { today: string }) {
  const [birthDate, setBirthDate] = useState<DateValue>(undefined);
  const [usedMonths, setUsedMonths] = useState("");
  const [workDays, setWorkDays] = useState("22");
  const [mode, setMode] = useState<"full" | "part">("full");
  const [weekly, setWeekly] = useState("");

  const result = useMemo(() => {
    if (!birthDate) return null;
    return calcChildcare({
      birthDate,
      usedMonths: usedMonths ? Number(usedMonths) : 0,
      workDaysPerMonth: workDays ? Number(workDays) : 22,
      weeklyHours: mode === "part" && weekly ? Number(weekly) : 0,
      today,
    });
  }, [birthDate, usedMonths, workDays, mode, weekly, today]);

  const tracked = useRef(false);
  useEffect(() => {
    if (result?.status === "ok" && !tracked.current) {
      tracked.current = true;
      track("calc_submit", { calc: "childcare-time" });
    }
  }, [result]);

  // 주소 파라미터 프리필 — /calculator/childcare-time?birth=2021-05-01&used=12 로 열면 채워진다.
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (typeof window === "undefined") return;
    const p = parseChildcareParams(new URLSearchParams(window.location.search));
    if (p.birthDate) setBirthDate(p.birthDate as DateValue);
    if (p.usedMonths !== undefined) setUsedMonths(String(p.usedMonths));
    if (p.workDays !== undefined) setWorkDays(String(p.workDays));
    if (p.mode) setMode(p.mode);
    if (p.weekly !== undefined) setWeekly(String(p.weekly));
    setReady(true);
  }, []);

  useEffect(() => {
    if (!ready || typeof window === "undefined") return;
    const query = buildChildcareQuery({
      birthDate: typeof birthDate === "string" ? birthDate : "",
      usedMonths: usedMonths === "" ? 0 : Number(usedMonths),
      workDays: workDays === "" ? 22 : Number(workDays),
      mode,
      weekly: weekly === "" ? 0 : Number(weekly),
    });
    window.history.replaceState(null, "", query ? `${window.location.pathname}?${query}` : window.location.pathname);
  }, [ready, birthDate, usedMonths, workDays, mode, weekly]);

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <div className="mx-auto max-w-2xl px-4 py-10">
        <VStack gap={3} align="start" className="mb-6">
          <Button variant="ghost" size="sm" href="/calculator" label="계산기 목록" />
          <VStack gap={0.5}>
            <Heading level={1}>육아시간 계산기</Heading>
            <Text as="p" size="sm" color="secondary">만 8세 이하·36개월·1일 2시간 — 「지방공무원 복무규정」 제7조의7⑧</Text>
          </VStack>
        </VStack>

        <Card elevation="low" padding={5}>
          <VStack gap={5}>
            <DateInput
              label="자녀 생년월일"
              description="만 8세 이하 또는 초등학교 2학년 이하 자녀가 대상이에요"
              value={birthDate}
              max={today as DateValue}
              onChange={(v) => setBirthDate(v)}
            />

            <HStack gap={3} align="start">
              <TextInput
                label="지금까지 사용한 개월"
                description="36개월 중 사용한 개월"
                inputMode="numeric"
                value={usedMonths}
                onChange={(raw) => setUsedMonths(raw.replace(/[^0-9]/g, ""))}
                placeholder="예: 12"
                width="100%"
              />
              <TextInput
                label="월 평균 근무일"
                inputMode="numeric"
                value={workDays}
                onChange={(raw) => setWorkDays(raw.replace(/[^0-9]/g, ""))}
                placeholder="22"
                width="100%"
              />
            </HStack>

            <VStack gap={2}>
              <Text as="p" size="sm" weight="semibold">근무 형태</Text>
              <SegmentedControl label="근무 형태" layout="fill" value={mode} onChange={(v) => setMode(v as "full" | "part")}>
                <SegmentedControlItem value="full" label="전일제" />
                <SegmentedControlItem value="part" label="시간선택제" />
              </SegmentedControl>
              {mode === "part" && (
                <TextInput
                  label="주당 근무시간"
                  description="하루 근무시간이 4시간 이하면 1일 1시간만 쓸 수 있어요"
                  inputMode="numeric"
                  value={weekly}
                  onChange={(raw) => setWeekly(raw.replace(/[^0-9]/g, ""))}
                  placeholder="예: 20"
                  width="100%"
                />
              )}
            </VStack>
          </VStack>
        </Card>

        {!birthDate && (
          <div className="mt-4">
            <Banner status="info" title="자녀 생년월일을 고르면 결과가 나와요" description="대상 여부와 남은 시간을 계산합니다." />
          </div>
        )}

        {result && (
          <VStack gap={3} className="mt-4">
            {result.status === "not-eligible-age" && (
              <Banner
                status="warning"
                title="대상 나이를 넘었어요"
                description="육아시간은 만 8세 이하 또는 초등학교 2학년 이하 자녀가 대상이에요. 다른 제도(가족돌봄휴가 등)를 확인해 보세요."
              />
            )}
            {result.status === "used-up" && (
              <Banner
                status="info"
                title="36개월을 다 썼어요"
                description="사용한 개월이 36개월이면 남은 육아시간이 없어요. 육아휴직·모성보호시간은 별개예요."
              />
            )}

            {result.status === "ok" && (
              <>
                <Card variant="blue" padding={5}>
                  <VStack gap={1}>
                    <Text as="p" size="sm" color="secondary">남은 육아시간</Text>
                    <Text as="p" size="3xl" weight="bold" color="accent">{fmt(result.totalHours)}시간</Text>
                    <Text as="p" size="sm">
                      {result.usableMonths}개월 × {result.workDaysPerMonth}일 × {result.hoursPerDay}시간 · 월 {fmt(result.hoursPerMonth)}시간
                    </Text>
                    {result.endsAt && (
                      <Text as="p" size="sm" color="secondary">
                        지금부터 매달 쓴다면 {result.endsAt.slice(0, 4)}년 {Number(result.endsAt.slice(5, 7))}월까지 쓸 수 있어요.
                      </Text>
                    )}
                  </VStack>
                </Card>

                <Card elevation="low" padding={5}>
                  <VStack gap={3}>
                    <Heading level={2}>계산 내역</Heading>
                    <div className="divide-y divide-[var(--border)]">
                      <HStack justify="between" className="py-2">
                        <Text size="sm" color="secondary">36개월 중 남은 개월</Text>
                        <Text size="sm" weight="semibold">{result.remainingMonths}개월</Text>
                      </HStack>
                      <HStack justify="between" className="py-2">
                        <Text size="sm" color="secondary">대상 나이까지 남은 개월</Text>
                        <Text size="sm" weight="semibold">
                          {result.monthsUntilAgeLimit === null ? "확인 필요" : `${result.monthsUntilAgeLimit}개월`}
                        </Text>
                      </HStack>
                      <HStack justify="between" className="py-2">
                        <Text size="sm" color="secondary">실제로 쓸 수 있는 개월</Text>
                        <Text size="sm" weight="semibold">{result.usableMonths}개월</Text>
                      </HStack>
                      <HStack justify="between" className="py-2">
                        <Text size="sm" color="secondary">1일 사용 시간</Text>
                        <Text size="sm" weight="semibold">{result.hoursPerDay}시간</Text>
                      </HStack>
                    </div>
                    <Text as="p" size="sm" color="secondary">
                      만 나이 {result.age}세 · 대상은 만 8세 이하(초등학교 2학년 이하)예요.
                    </Text>
                  </VStack>
                </Card>

                <AdGate surface="in-article" slot="calc-mid" className="ad-banner-wrap" />

                <Card variant="muted" padding={5}>
                  <VStack gap={2}>
                    <Heading level={2}>근거와 가정</Heading>
                    <Text as="p" size="sm">
                      <a href={CHILDCARE_BASIS.url} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 text-[var(--accent-dark)]">
                        {CHILDCARE_BASIS.label}
                      </a>
                    </Text>
                    <ul className="list-disc space-y-1 pl-5 text-sm text-[var(--text-muted)]">
                      {CHILDCARE_ASSUMPTIONS.map((a) => (
                        <li key={a}>{a}</li>
                      ))}
                    </ul>
                    <Text as="p" size="sm" color="secondary">
                      확인일 {CHILDCARE_BASIS.verifiedAt} · 정확한 사용 가능 시간은 소속 기관 복무 담당에 확인하세요.
                    </Text>
                  </VStack>
                </Card>
              </>
            )}
          </VStack>
        )}

        <div className="mt-6 text-center">
          <Button variant="ghost" label="교직원 연가 일수 계산기 →" href="/calculator/leave" />
        </div>
      </div>
    </div>
  );
}
