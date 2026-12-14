import type { MetadataRoute } from "next";
import { SITE_URL } from "@/lib/site";

/**
 * 개인 화면·쓰기 API·로그인·운영자 화면은 색인·크롤 제외. 검색엔진과 AI 검색 크롤러는 명시적으로 허용.
 *
 * 2026-12-14 점검: 예전에는 `/api/` 를 통째로 막았는데 llms.txt 는 `/api/programs` 같은 읽기 전용
 * 경로를 "여기서 받아 가라"고 안내하고 있었다 — robots 를 지키는 크롤러·에이전트에게 그 경로가
 * 보이지 않아 스스로 유입을 막고 있었다. **공개 읽기 API 만 열고**(READ_ONLY_APIS) 인증·개인·쓰기
 * 경로는 그대로 막는다. robots 는 경로만 보므로 GET/POST 를 가릴 수 없어, 공개 목록 API 만 연다.
 */
// 공개 읽기 전용 — 인증 없이 GET 만 있고 응답이 공개 자료인 것
const READ_ONLY_APIS = ["/api/programs", "/api/stats", "/api/post", "/api/calc"];
// 개인·인증·쓰기 — 계속 차단
const PRIVATE = [
  "/api/",
  "/mypage",
  "/auth/",
  "/admin/",
  "/api/auth/",
  "/api/account",
  "/api/admin/",
  "/api/bookmarks",
  "/api/community/",
];
const AI_BOTS = [
  "GPTBot", "OAI-SearchBot", "ChatGPT-User",
  "ClaudeBot", "Claude-SearchBot", "Claude-User",
  "PerplexityBot", "Perplexity-User",
  "Google-Extended", "Applebot-Extended",
];

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      // allow 와 disallow 가 함께 맞으면 **더 긴(구체적인) 규칙**이 이긴다 — `/api/programs` 가
      // `/api/` 보다 길어 허용되고, 그 밖의 `/api/...` 는 계속 막힌다.
      { userAgent: "*", allow: ["/", ...READ_ONLY_APIS], disallow: PRIVATE },
      { userAgent: AI_BOTS, allow: ["/", ...READ_ONLY_APIS], disallow: PRIVATE },
    ],
    sitemap: `${SITE_URL}/sitemap.xml`,
    host: SITE_URL,
  };
}
