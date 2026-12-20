"use client";

/**
 * `/open` 의 검색 상자 — 홈과 같은 모양·같은 주소(`/?q=`)로 보낸다 (2026-12-20).
 *
 * 왜: `/open` 은 "지금 볼 수 있는 자료"를 훑는 화면인데 검색창이 없어, 찾는 말이 있으면
 * 홈으로 돌아가야 했다. 검색 결과는 홈이 이미 그리므로, 이 상자는 **주소만 넘긴다**:
 * `/?q=…&sort=deadline`(마감임박순). 그래서 결과 화면은 홈 하나로 유지되고(중복 화면·중복 색인 없음),
 * `/open` 은 배포 때 그린 HTML 그대로다.
 *
 * 값을 옮기는 방법: Astryx `TextInput` 은 `name` 을 받지 않아(라벨·상태를 자기가 그리는 입력),
 * 폼이 실제로 보내는 값은 **숨은 입력**이 들고 있는다. 그래서 자바스크립트가 없어도 폼 전송은 되고
 * (그때는 홈 첫 화면으로 간다), 자바스크립트가 있으면 검색어까지 함께 넘어간다.
 */
import { useState } from "react";
import { Button } from "@astryxdesign/core/Button";
import { TextInput } from "@astryxdesign/core/TextInput";

export default function OpenSearch({ placeholder = "자료명·교육청·분야 검색" }: { placeholder?: string }) {
  const [q, setQ] = useState("");
  return (
    <form action="/" method="get" role="search" className="flex items-center gap-2">
      <TextInput
        label="교직원 자료 검색"
        isLabelHidden
        type="search"
        size="lg"
        startIcon="search"
        width="100%"
        value={q}
        onChange={setQ}
        placeholder={placeholder}
        enterKeyHint="search"
      />
      {/* 폼이 보내는 값 — 검색어와 정렬(마감임박순) */}
      <input type="hidden" name="q" value={q} />
      <input type="hidden" name="sort" value="deadline" />
      <Button type="submit" variant="primary" size="lg" label="검색" className="shrink-0" />
    </form>
  );
}
