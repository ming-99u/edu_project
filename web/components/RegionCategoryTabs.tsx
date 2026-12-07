"use client";

import { Badge } from "@astryxdesign/core/Badge";
import { TabList, Tab } from "@astryxdesign/core/TabList";
import { useRouter, usePathname } from "next/navigation";
import { categoryLabel } from "@/lib/constants";
import { visibleCategoryTabs } from "@/lib/category-tabs";

interface RegionCategoryTabsProps {
  activeCat: string;
  counts?: Record<string, number>;
  /**
   * 분야를 골랐을 때 할 일 — 주소만 바꾸고 화면은 부모(RegionProgramList)가 다시 그린다.
   * 없으면 이 컴포넌트가 주소를 바꾸고 라우터에 맡긴다(예전 동작).
   */
  onSelect?: (cat: string) => void;
}

export default function RegionCategoryTabs({ activeCat, counts, onSelect }: RegionCategoryTabsProps) {
  const router = useRouter();
  const pathname = usePathname();

  const handleChange = (cat: string) => {
    if (onSelect) {
      onSelect(cat);
      return;
    }
    if (cat === "전체") {
      router.push(pathname);
    } else {
      router.push(`${pathname}?cat=${encodeURIComponent(cat)}`);
    }
  };

  // 홈(HomeClient)의 분야 탭과 같은 모양 — 좁으면 가로로 밀린다.
  // 0건 분야는 탭에서 뺐다 — 숫자 없는 탭을 눌러도 빈 목록이라 헛걸음이다(2026-12-07).
  // 건수를 못 읽었거나(undefined) 조회가 실패했으면({}) 분야를 모두 보여 준다 — lib/category-tabs.ts
  const tabs = visibleCategoryTabs(counts, activeCat);
  return (
    <TabList value={activeCat} onChange={handleChange} hasDivider>
      {tabs.map(({ name }) => {
        const count = name === "전체" ? undefined : counts?.[name];
        return (
          <Tab
            key={name}
            value={name}
            label={categoryLabel(name)}
            endContent={count !== undefined && count > 0 ? <Badge label={count} /> : undefined}
          />
        );
      })}
    </TabList>
  );
}
