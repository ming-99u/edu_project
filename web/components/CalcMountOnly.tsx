"use client";

/**
 * 계산기를 **브라우저에서만** 붙이는 감싸개.
 *
 * 조건이 담긴 계산기 주소(`/calculator/welfare?office=경기…`)는 서버가 결과 요약을 그려 주는데
 * (app/calculator/welfare/result), 그 화면에서 계산기까지 서버가 그리면 요청마다 SSR 비용이 커진다
 * (Workers 무료 플랜 CPU 10ms, docs/isr-cache.md). 서버 HTML 은 요약만 담고, 계산기는 마운트 뒤에
 * 붙여도 사용자가 보는 화면은 같다 — 계산기는 원래부터 입력값을 브라우저에서만 다룬다.
 */
import { useEffect, useState, type ReactNode } from "react";

export default function CalcMountOnly({ children }: { children: ReactNode }) {
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  return mounted ? <>{children}</> : null;
}
