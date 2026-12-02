"use client";

/**
 * 교직원 연가 일수 계산기 (클라이언트).
 *
 * 계산은 브라우저에서만 한다 — 서버 왕복 0(Cloudflare 무료 CPU 와 무관)이고 입력값(임용일·사용 연가)이
 * 서버에 남지 않는다. 산식은 lib/calc-leave.ts, 근거는 「지방공무원 복무규정」 제7조(2024-07-02 개정).
 */
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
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
import { buildLeaveQuery, parseLeaveParams } from "@/lib/calc-params";
import { track } from "@/lib/track";
import {
  LEAVE_ASSUMPTIONS,
  LEAVE_BASIS,
  MAX_COMPENSATION_DAYS,
  calcLeave,
  monthsBetween,
  type StaffKind,
} from "@/lib/calc-leave";

const KIND_LABEL: Record<StaffKind, string> = {
  teacher: "교원",
  official: "지방공무원",
  staff: "교육공무직",
};

export default function LeaveCalculator({ today }: { today: string }) {
  const [kind, setKind] = useState<StaffKind>("official");
  const [hiredAt, setHiredAt] = useState<DateValue>(undefined);
  const [weekly, setWeekly] = useState("");
  const [used, setUsed] = useState("");
  const [similar, setSimilar] = useState(false);
  const [noAbsence, setNoAbsence] = useState(false);
  const [noSick, setNoSick] = useState(false);

  const months = hiredAt ? monthsBetween(hiredAt, today) : null;
  const result = useMemo(() => {
    if (months === null) return null;
    return calcLeave({
      months,
      kind,
      similarCareer: similar,
      weeklyHours: weekly ? Number(weekly) : 0,
      used: used ? Number(used) : 0,
      noAbsence,
      noSickLeaveOrUnpaid: noSick,
    });
  }, [months, kind, similar, weekly, used, noAbsence, noSick]);

  const tracked = useRef(false);
  useEffect(() => {
    if (result && !tracked.current) {
      tracked.current = true;
      track("calc_submit", { calc: "leave" });
    }
  }, [result]);

  // 주소 파라미터 프리필 — /calculator/leave?hired=2019-03-01&used=6 로 열면 그 값이 채워진다.
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (typeof window === "undefined") return;
    const p = parseLeaveParams(new URLSearchParams(window.location.search));
    if (p.kind) setKind(p.kind);
    if (p.hiredAt) setHiredAt(p.hiredAt as DateValue);
    if (p.used !== undefined) setUsed(String(p.used));
    if (p.weekly !== undefined) setWeekly(String(p.weekly));
    if (p.similar !== undefined) setSimilar(p.similar);
    if (p.noAbsence !== undefined) setNoAbsence(p.noAbsence);
    if (p.noSick !== undefined) setNoSick(p.noSick);
    setReady(true);
  }, []);

  // 입력이 바뀌면 주소를 함께 고친다 — 같은 조건을 링크로 공유할 수 있게
  useEffect(() => {
    if (!ready || typeof window === "undefined") return;
    const query = buildLeaveQuery({
      kind,
      hiredAt: typeof hiredAt === "string" ? hiredAt : "",
      used: used === "" ? 0 : Number(used),
      weekly: weekly === "" ? 0 : Number(weekly),
      similar,
      noAbsence,
      noSick,
    });
    window.history.replaceState(null, "", query ? `${window.location.pathname}?${query}` : window.location.pathname);
  }, [ready, kind, hiredAt, used, weekly, similar, noAbsence, noSick]);

  const weeks = months === null ? "" : months >= 12 ? `${Math.floor(months / 12)}년 ${months % 12}개월` : `${months}개월`;

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <div className="mx-auto max-w-2xl px-4 py-10">
        <VStack gap={3} align="start" className="mb-6">
          <Button variant="ghost" size="sm" href="/calculator" label="계산기 목록" />
          <VStack gap={0.5}>
            <Heading level={1}>교직원 연가 일수 계산기</Heading>
            <Text as="p" size="sm" color="secondary">2024년 7월 2일 개정 「지방공무원 복무규정」 제7조 기준</Text>
          </VStack>
        </VStack>

        <Card elevation="low" padding={5}>
          <VStack gap={5}>
            <VStack gap={2}>
              <Text as="p" size="sm" weight="semibold">구분</Text>
              <SegmentedControl label="구분" layout="fill" value={kind} onChange={(v) => setKind(v as StaffKind)}>
                <SegmentedControlItem value="teacher" label="교원" />
                <SegmentedControlItem value="official" label="지방공무원" />
                <SegmentedControlItem value="staff" label="교육공무직" />
              </SegmentedControl>
              {kind === "teacher" && (
                <Text as="p" size="sm" color="secondary">
                  교원은 「교원휴가에 관한 예규」를 따릅니다. 아래 값은 같은 표로 계산한 참고값이에요.
                </Text>
              )}
            </VStack>

            <DateInput
              label="임용일"
              description="재직기간은 임용일부터 오늘까지로 계산해요"
              value={hiredAt}
              max={today as DateValue}
              onChange={(v) => setHiredAt(v)}
            />
            {months !== null && (
              <Text as="p" size="sm" color="secondary">재직기간 {weeks} ({months}개월)</Text>
            )}

            <HStack gap={3} align="start">
              <TextInput
                label="올해 사용한 연가 (일)"
                inputMode="numeric"
                value={used}
                onChange={(raw) => setUsed(raw.replace(/[^0-9.]/g, ""))}
                placeholder="예: 6"
                width="100%"
              />
              <TextInput
                label="시간선택제 주당 근무시간"
                description="전일제면 비워 두세요"
                inputMode="numeric"
                value={weekly}
                onChange={(raw) => setWeekly(raw.replace(/[^0-9]/g, ""))}
                placeholder="예: 20"
                width="100%"
              />
            </HStack>

            <VStack gap={2}>
              <Text as="p" size="sm" weight="semibold">해당하는 항목</Text>
              <CheckboxInput
                label="경력직·특수경력직 5년 미만이고, 조례가 정한 유사경력이 있어요 (+3일)"
                value={similar}
                onChange={setSimilar}
              />
              <CheckboxInput
                label="올해 결근·정직·강등·직위해제가 없어요"
                value={noAbsence}
                onChange={setNoAbsence}
              />
              <CheckboxInput
                label="올해 병가가 없거나, 연가보상비를 받지 못한 잔여 연가가 있어요 (내년 +1일)"
                value={noSick}
                onChange={setNoSick}
              />
            </VStack>
          </VStack>
        </Card>

        {!hiredAt && (
          <div className="mt-4">
            <Banner status="info" title="임용일을 고르면 결과가 나와요" description="재직기간으로 연가 일수를 계산합니다." />
          </div>
        )}

        {result && (
          <VStack gap={3} className="mt-4">
            <Card variant="blue" padding={5}>
              <VStack gap={1}>
                <Text as="p" size="sm" color="secondary">올해 연가</Text>
                <Text as="p" size="3xl" weight="bold" color="accent">{result.entitlement}일</Text>
                <Text as="p" size="sm">
                  사용 {result.used}일 · 남은 {result.remaining}일 · 연가보상 가능 {result.compensable}일
                </Text>
                {result.referenceOnly && (
                  <Text as="p" size="sm" color="secondary">
                    교원 참고값 — 정확한 일수는 「교원휴가에 관한 예규」와 학교 복무 담당에 확인하세요.
                  </Text>
                )}
              </VStack>
            </Card>

            <Card elevation="low" padding={5}>
              <VStack gap={3}>
                <Heading level={2}>계산 내역</Heading>
                <div className="divide-y divide-[var(--border)]">
                  <HStack justify="between" className="py-2">
                    <Text size="sm" color="secondary">기본 연가 ({KIND_LABEL[kind]} · {months}개월)</Text>
                    <Text size="sm" weight="semibold">{result.table}일</Text>
                  </HStack>
                  {result.similarBonus > 0 && (
                    <HStack justify="between" className="py-2">
                      <Text size="sm" color="secondary">유사경력 가산 (5년 미만)</Text>
                      <Text size="sm" weight="semibold">+{result.similarBonus}일</Text>
                    </HStack>
                  )}
                  {result.ratio !== 1 && (
                    <HStack justify="between" className="py-2">
                      <Text size="sm" color="secondary">시간선택제 환산 (주 {weekly}시간 · {result.ratio * 100}%)</Text>
                      <Text size="sm" weight="semibold">{result.entitlement}일</Text>
                    </HStack>
                  )}
                  <HStack justify="between" className="py-2">
                    <Text size="sm" color="secondary">연가보상 상한</Text>
                    <Text size="sm" weight="semibold">{MAX_COMPENSATION_DAYS}일</Text>
                  </HStack>
                  <HStack justify="between" className="py-2">
                    <Text size="sm" color="secondary">내년 예상 가산</Text>
                    <Text size="sm" weight="semibold">{result.nextYearBonus ? "+1일" : "없음"}</Text>
                  </HStack>
                </div>
              </VStack>
            </Card>

            <AdGate surface="in-article" slot="calc-mid" className="ad-banner-wrap" />

            <Card variant="muted" padding={5}>
              <VStack gap={2}>
                <Heading level={2}>근거와 가정</Heading>
                <Text as="p" size="sm">
                  <a href={LEAVE_BASIS.url} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 text-[var(--accent-dark)]">
                    {LEAVE_BASIS.label}
                  </a>
                </Text>
                {kind === "teacher" && (
                  <Text as="p" size="sm" color="secondary">{LEAVE_BASIS.teachers.label}</Text>
                )}
                <ul className="list-disc space-y-1 pl-5 text-sm text-[var(--text-muted)]">
                  {LEAVE_ASSUMPTIONS.map((a) => (
                    <li key={a}>{a}</li>
                  ))}
                </ul>
                <Text as="p" size="sm" color="secondary">
                  확인일 {LEAVE_BASIS.verifiedAt} · 정확한 값은 소속 기관 인사·복무 담당에 확인하세요.
                </Text>
              </VStack>
            </Card>
          </VStack>
        )}

        <div className="mt-6 text-center">
          <Button variant="ghost" label="교직원 육아시간 계산기 →" href="/calculator/childcare-time" />
        </div>
      </div>
    </div>
  );
}
