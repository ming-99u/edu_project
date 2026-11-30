/**
 * 카테고리 아이콘 — 이모지 대신 단색 라인 아이콘.
 * 이모지는 OS·브라우저마다 모양이 달라 통일감을 깨뜨린다.
 */
const PATHS: Record<string, string> = {
  전체: "M4 6h16M4 12h16M4 18h16",
  // 선물 상자 — 맞춤형복지
  맞춤형복지: "M20 12v9H4v-9M2 7h20v5H2zM12 7v14M12 7C12 4 10.5 2 8.5 2 7 2 6 3.2 6 4.5 6 6.2 8 7 12 7zM12 7c0-3 1.5-5 3.5-5C17 2 18 3.2 18 4.5 18 6.2 16 7 12 7z",
  // 달력 — 복무·휴가
  "복무·휴가": "M4 5h16v15H4zM8 3v4M16 3v4M4 10h16M8 14h2M14 14h2M8 17h2",
  // 동전 — 수당·급여
  "수당·급여": "M12 3a9 9 0 100 18 9 9 0 000-18zM9 9.5C9 8 10.3 7 12 7s3 1 3 2.5c0 3-6 1.5-6 4.5 0 1.5 1.3 2.5 3 2.5s3-1 3-2.5M12 5.5v2M12 16.5v2",
  // 학사모 — 연수·자격
  "연수·자격": "M12 4L2 9l10 5 10-5-10-5zM5 11v5c0 1.7 3.1 3 7 3s7-1.3 7-3v-5",
  // 명찰/서류 — 기간제·공무직
  "기간제·공무직": "M6 3h12v18H6zM9 7h6M9 11h6M9 15h4M15 3v4h3v3",
  // 카드 — 제휴·생활
  "제휴·생활": "M3 6h18v12H3zM3 10h18M7 15h3",
};

export default function CategoryIcon({
  name,
  className = "w-3.5 h-3.5",
}: {
  name: string;
  className?: string;
}) {
  const d = PATHS[name] ?? PATHS["맞춤형복지"];
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={d} />
    </svg>
  );
}
