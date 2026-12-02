/**
 * 맞춤형복지 계산기 기준값 — DB(pipeline/sql/004_calc_rules.sql) → 코드 기본값 순서로 읽는다.
 *
 * 왜 DB 를 먼저 보나
 *  `lib/calc-welfare.ts` 의 17개 교육청 값은 사람이 지침에서 옮긴 상수다. 교육청이 지침을 고쳐도
 *  아무도 그 파일을 고치지 않으면 계산기가 옛 값을 계속 보여 준다. 그래서 수집 파이프라인이
 *  지침 글에서 배정 점수를 뽑아 `edu_calc_rules`(status='applied')에 남기고, 화면은 그 값을 먼저 쓴다.
 *
 * 지키는 것
 *  1) 004 를 실행하지 않은 DB·표 조회 실패·빌드 중 env 없음에서도 페이지가 그대로 뜬다 — 코드 기본값.
 *  2) DB 값은 **뽑힌 칸만** 덮는다(applyOfficeRules). 범위 밖 값·형식 오류는 기본값을 유지한다.
 *  3) 공개 view(`edu_calc_rules_public`)만 읽는다 — 'pending' 후보(사람 확인 전)는 화면에 나가지 않는다.
 */
import { applyOfficeRules, WELFARE_OFFICES, type OfficeRuleOverride, type WelfareOffice } from "./calc-welfare";
import { publicDb } from "./supabase";

const COLUMNS = "code,payload,year,verified,source_label,updated_at";

/** 표·view 가 없어도 로그는 한 번만 */
let warned = false;
function noteMissing(err: { code?: string; message?: string }) {
  if (warned) return;
  warned = true;
  console.warn(
    "[calc-rules] 계산기 기준값 표가 없습니다 — 004_calc_rules.sql 을 실행하면 지침 값이 자동 반영됩니다:",
    err.message,
  );
}

function isMissingRelation(err: { code?: string; message?: string } | null): boolean {
  if (!err) return false;
  const code = err.code ?? "";
  return code === "42P01" || code === "PGRST205" || /does not exist|schema cache/i.test(err.message ?? "");
}

/**
 * 계산기에 쓸 17개 교육청 규칙 — DB 값(있으면)을 코드 기본값 위에 덮는다.
 * 실패하면 코드 기본값 그대로. (계산기 페이지는 ISR 30분/5분 캐시라 지침 갱신이 조금 늦게 보인다.)
 */
export async function loadWelfareOffices(): Promise<WelfareOffice[]> {
  try {
    const { data, error } = await publicDb()
      .from("edu_calc_rules_public")
      .select(COLUMNS)
      .eq("kind", "welfare");
    if (error) {
      if (isMissingRelation(error)) noteMissing(error);
      else console.warn("[calc-rules] 계산기 기준값 조회 실패:", error.message);
      return WELFARE_OFFICES;
    }
    const rows = (data ?? []) as unknown as OfficeRuleOverride[];
    if (!rows.length) return WELFARE_OFFICES;
    return applyOfficeRules(WELFARE_OFFICES, rows);
  } catch (error) {
    // env 가 없는 빌드 단계(publicDb 생성 실패)에서도 페이지가 떠야 한다
    console.warn("[calc-rules] 계산기 기준값을 읽지 못해 코드 기본값을 씁니다:", error instanceof Error ? error.message : error);
    return WELFARE_OFFICES;
  }
}
