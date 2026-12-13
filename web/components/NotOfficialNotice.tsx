"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { showsNotOfficialNotice } from "@/lib/ad-policy";

/**
 * 광고가 나오는 화면 맨 위의 한 줄 고지.
 * 이름 때문에 교육청 사이트로 오인하지 않도록, 광고보다 먼저 보이게 둔다.
 */
export default function NotOfficialNotice() {
  const pathname = usePathname() || "/";
  if (!showsNotOfficialNotice(pathname)) return null;
  return (
    <div className="not-official-notice" role="note">
      <p>
        <span aria-hidden="true">ⓘ</span> 교원모아는 <strong>교육청 공식 사이트가 아닌</strong> 민간 정보 서비스예요.{" "}
        {/* `배정·지급` 은 한 덩어리로 둔다 — 좁은 폭에서 구분점(·) 뒤가 줄바꿈돼 "배정·" 만 줄 끝에 남았다(2026-12-13) */}
        <span className="whitespace-nowrap">배정·지급은</span> 소속 교육청에서 확인하세요.{" "}
        <Link href="/about">자세히</Link>
      </p>
    </div>
  );
}
