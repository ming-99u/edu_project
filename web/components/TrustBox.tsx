/**
 * 상세 하단 신뢰 박스 — 출처·최종 확인일·민간 서비스 고지·오류 신고 (2026-12-04).
 *
 * 왜 필요한가
 *  교원모아는 교육청 게시판 자료를 정리한 민간 사이트다. 그런데 상세 맨 아래에는 그 말이 푸터에만
 *  있었다. 검색으로 들어와 본문만 읽는 사람은 교육청 공식 안내로 오해할 수 있다. 맨 아래에
 *  ① 자료 출처(어느 교육청 게시판인지) ② 최종 확인일 ③ 민간 서비스 고지 ④ 오류 신고 길을 고정한다.
 */
import Link from "next/link";

export default function TrustBox({
  source,
  agency,
  contact,
  checkedAt,
  officialUrl,
  className,
}: {
  /** 출처 사이트 이름 (예: 복지로, 정부24) */
  source?: string;
  /** 담당 기관 (예: 보건복지부 아동복지과) */
  agency?: string;
  /** 문의처 — 있으면 함께 */
  contact?: string;
  /** 원문 정보 확인일 (YYYY-MM-DD...) */
  checkedAt?: string;
  /** 공고 원문 주소 — 있으면 '원문 보기' 링크 */
  officialUrl?: string;
  className?: string;
}) {
  return (
    <aside
      aria-label="정보 출처와 이용 안내"
      className={`rounded-xl border border-[var(--border)] bg-[var(--surface-subtle,#f8fafc)] p-5 text-[13px] leading-relaxed text-[var(--text-muted)]${className ? ` ${className}` : ""}`}
    >
      <dl className="space-y-1.5">
        {(source || agency) && (
          <div className="flex gap-2">
            <dt className="w-24 shrink-0 font-semibold text-[var(--text-subtle)]">정보 제공 기관</dt>
            <dd className="min-w-0">
              {[source, agency].filter(Boolean).join(" · ")}
              {officialUrl && (
                <>
                  {" "}
                  <a href={officialUrl} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">
                    원문 보기 ↗
                  </a>
                </>
              )}
            </dd>
          </div>
        )}
        <div className="flex gap-2">
          <dt className="w-24 shrink-0 font-semibold text-[var(--text-subtle)]">최종 확인일</dt>
          <dd>{checkedAt ? checkedAt.slice(0, 10) : "공고 원문에서 확인해 주세요"}</dd>
        </div>
        {contact && (
          <div className="flex gap-2">
            <dt className="w-24 shrink-0 font-semibold text-[var(--text-subtle)]">문의</dt>
            <dd className="min-w-0">{contact}</dd>
          </div>
        )}
      </dl>

      <p className="mt-3 border-t border-[var(--border)] pt-3">
        교원모아는 교육청 게시판에 공개된 자료를 정리해 보여 주는 <strong className="text-[var(--text)]">민간 정보 제공 서비스</strong>입니다.
        교육청·학교 공식 사이트가 아니며, 자격·금액·기간·적용 대상은 반드시 원문 자료에서 확인해 주세요.
      </p>
      <p className="mt-1.5">
        내용이 틀렸거나 바뀐 점을 발견하셨나요?{" "}
        <Link href="/contact" className="font-semibold text-[var(--accent-dark)] underline underline-offset-2">
          오류 신고하기
        </Link>
        {" "}— 확인 후 바로 고치겠습니다.
      </p>
    </aside>
  );
}
