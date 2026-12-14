/**
 * 상세 페이지의 **실무 체크포인트** 카드 — 결재선·단계·서류·시기·NEIS 경로.
 *
 * 교직원이 자료를 열었을 때 실제로 막히는 지점은 내용이 아니라 절차다. 그래서 한눈에 보기 바로 아래에
 * 절차만 따로 모아 둔다. 값은 원문 첨부에서 뽑은 것만(lib/practice.ts)이고, 없으면 블록 자체를 그리지 않는다.
 *
 * 품질 규칙(pipeline refine.build_practice 와 같은 약속)
 *  - 원문에 없는 절차·서류·메뉴 경로는 쓰지 않는다 → 빈 칸은 그리지 않는다.
 *  - 절차가 원문에 일부만 적혀 있으면(confidence low) "담당 기관에 확인" 안내를 붙인다.
 *  - 근거 인용은 접히는 "근거 보기"에 원문 문장 그대로 둔다 — 이 사이트가 원문 기반임을 보여 주는 장치.
 */
import { Banner } from "@astryxdesign/core/Banner";
import { Badge } from "@astryxdesign/core/Badge";
import { Card } from "@astryxdesign/core/Card";
import { Collapsible } from "@astryxdesign/core/Collapsible";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { APPROVAL_LABEL, isThinPractice, type ProgramPractice } from "@/lib/practice";

interface Props {
  practice: ProgramPractice;
  color: string;
  /** 출처(교육청) 이름 — "○○교육청 자료 기준" 문구에 쓴다 */
  source?: string;
}

function SubHeading({ children, color }: { children: React.ReactNode; color: string }) {
  return (
    <Heading level={3} className="mb-2 text-[15px]">
      <span className="mr-2 inline-block h-3 w-0.5 rounded-full align-middle" style={{ backgroundColor: color }} />
      {children}
    </Heading>
  );
}

export default function PracticeCheckpoint({ practice, color, source }: Props) {
  const { approvalPath, approvalNote, steps, docs, season, systems, basis, confidence } = practice;
  const approval = approvalNote || (approvalPath !== "unknown" ? APPROVAL_LABEL[approvalPath] : "");

  // 「NEIS > 기본」 한 줄만 있는 자료 — 제목·경고문만 있는 빈 카드는 "덜 만든 기능"으로 보인다.
  // 내용이 없는 블록은 그리지 않고, 본문·원문 첨부로 흐름을 이어 준다 (2026-12-04)
  if (isThinPractice(practice)) return null;

  return (
    <section aria-labelledby="practice">
      <Card elevation="low" padding={6}>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <Heading level={2} id="practice">실무 체크포인트</Heading>
          {approvalPath !== "unknown" && <Badge variant="info" label={APPROVAL_LABEL[approvalPath]} />}
        </div>
        <Text as="p" display="block" size="sm" color="secondary" className="mb-4">
          원문 첨부에 적힌 절차만 모았어요.{source ? ` ${source} 자료 기준입니다.` : ""}
        </Text>

        {confidence === "low" && (
          <div className="mb-4">
            <Banner
              status="warning"
              title="원문에 절차가 일부만 적혀 있어요"
              description="빈 칸은 담당 부서(행정실·교육청)에 확인해 주세요."
            />
          </div>
        )}

        {approval && (
          <div className="mb-4">
            <SubHeading color={color}>어디로 내나요</SubHeading>
            <Text as="p" display="block" size="sm" className="leading-relaxed">{approval}</Text>
          </div>
        )}

        {steps.length > 0 && (
          <div className="mb-4">
            <SubHeading color={color}>이 순서로 하세요</SubHeading>
            <ol className="space-y-2">
              {steps.map((step) => (
                <li key={`${step.n}-${step.action}`} className="flex items-start gap-2.5">
                  <span
                    className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[12px] font-bold text-white"
                    style={{ backgroundColor: color }}
                    aria-hidden="true"
                  >
                    {step.n}
                  </span>
                  <div className="min-w-0 text-sm leading-relaxed">
                    {step.actor && <span className="font-semibold text-[var(--text)]">{step.actor} </span>}
                    <span className="text-[var(--text-muted)]">{step.action}</span>
                    {step.system && <span className="ml-1 text-[13px] text-[var(--text-subtle)]">({step.system})</span>}
                    {step.note && <p className="mt-0.5 text-[13px] text-[var(--text-subtle)]">{step.note}</p>}
                  </div>
                </li>
              ))}
            </ol>
          </div>
        )}

        {docs.length > 0 && (
          <div className="mb-4">
            <SubHeading color={color}>챙겨야 하는 서류</SubHeading>
            <ul className="space-y-1.5">
              {docs.map((doc) => (
                <li key={`${doc.name}-${doc.form}`} className="flex items-start gap-2 text-sm leading-relaxed text-[var(--text-muted)]">
                  <span aria-hidden="true" className="mt-[9px] h-1.5 w-1.5 shrink-0 rounded-full" style={{ backgroundColor: color }} />
                  <span>
                    <span className="font-medium text-[var(--text)]">{doc.name}</span>
                    {doc.form && <span className="ml-1 text-[13px] text-[var(--text-subtle)]">{doc.form}</span>}
                    {doc.when && <span className="ml-1 text-[13px] text-[var(--text-subtle)]">· {doc.when}</span>}
                  </span>
                </li>
              ))}
            </ul>
            <Text as="p" display="block" size="sm" color="secondary" className="mt-2">
              서식 파일은 이 글의 첨부(관련 서식)에서 받을 수 있어요.
            </Text>
          </div>
        )}

        {season && (
          <div className="mb-4">
            <SubHeading color={color}>방학·학기 중에 되나요</SubHeading>
            <ul className="space-y-1 text-sm leading-relaxed text-[var(--text-muted)]">
              {season.vacation && <li>방학 중: {season.vacation}</li>}
              {season.semesterStart && <li>학기 초: {season.semesterStart}</li>}
              {season.note && <li>{season.note}</li>}
            </ul>
          </div>
        )}

        {systems.length > 0 && (
          <div className="mb-4">
            <SubHeading color={color}>NEIS·K-에듀파인 어디서</SubHeading>
            <ul className="space-y-1.5 text-sm leading-relaxed text-[var(--text-muted)]">
              {systems.map((s) => (
                <li key={`${s.system}-${s.path}`}>
                  <span className="font-medium text-[var(--text)]">{s.system}</span>
                  {s.path && <span> &gt; {s.path}</span>}
                  {s.note && <span className="ml-1 text-[13px] text-[var(--text-subtle)]">{s.note}</span>}
                </li>
              ))}
            </ul>
          </div>
        )}

        {basis.length > 0 && (
          <Collapsible
            className="pt-1"
            defaultIsOpen={false}
            trigger={<span className="text-[13px] font-semibold text-[var(--accent-dark)]">근거 보기</span>}
          >
            <ul className="mt-2 space-y-2">
              {basis.map((b) => (
                <li key={b.quote} className="rounded-[var(--r-sm)] border border-[var(--border)] p-2.5">
                  <p className="text-[13px] leading-relaxed text-[var(--text-muted)]">“{b.quote}”</p>
                  {b.from && <p className="mt-1 text-[12px] text-[var(--text-subtle)]">— {b.from}</p>}
                </li>
              ))}
            </ul>
            {/* 2026-12-14: 공고문 원문에 연도 오기(예: 면접일 2025)처럼 틀린 값이 있어도 인용은 그대로 둔다.
                위 요약·FAQ 는 바로잡은 값이라 서로 다를 수 있다는 것을 한 줄로 밝혀 둔다. */}
            <p className="mt-2 text-[12px] text-[var(--text-subtle)]">
              공고문 원문 문장을 그대로 옮겼습니다. 원문에 적힌 오기(연도·요일 등)도 그대로 남아 있을 수 있어요.
            </p>
          </Collapsible>
        )}

        <Text as="p" display="block" size="sm" color="secondary" className="mt-3 text-[13px]">
          절차·서류는 소속 교육청·학교 규정에 따라 다를 수 있어요. 최종 확인은 담당 부서에 하세요.
        </Text>
      </Card>
    </section>
  );
}
