# 엣지 캐시 (홈·상세 HTML 을 CDN 에서 바로 내보내기)

2026-12-04 추가. 대상: `web/edge-cache.mjs`, `web/wrangler.jsonc`

## 왜

- 네 사이트는 배포 때 HTML 을 다 만들어 둔다(`revalidate = false`). 그런데 그 HTML 은 OpenNext Worker 가
  R2 캐시에서 꺼내 오고, Cloudflare 는 **Worker 응답을 기본으로 CDN 에 캐시하지 않는다**
  (`cf-cache-status` 헤더가 비어 있었다).
- 그래서 방문자마다 Worker 실행 + R2 왕복이 붙었고, 홈 첫 응답이 1초를 넘는 경우가 있었다(TTFB 1.1~1.9초).
- 자료는 하루 한 번(06:10 수집 → 재배포)만 바뀐다. 공개 화면 HTML 은 1시간 동안 엣지에 그대로 둬도 된다.

## 어떻게

`wrangler.jsonc`

```jsonc
"main": "edge-cache.mjs",
"version_metadata": { "binding": "CF_VERSION_METADATA" }
```

`edge-cache.mjs` 는 `.open-next/worker.js` 를 감싸 `caches.default` 로 HTML 을 담는다.

- 담는 것: `GET` · 문서 요청(`Accept: text/html`) · 공개 경로 · 쿼리스트링 없음 · 200 · `Set-Cookie` 없음
- 담지 않는 것: `/admin` `/api` `/auth` `/me` `/mypage` `/community` (개인·회원 데이터), RSC·prefetch 요청,
  오류 응답
- 쿼리스트링이 붙은 `?cat=`·`?q=`·`?sort=` **필터·검색 주소**는 서버가 같은 목록 HTML 을 주므로
  응답에 `X-Robots-Tag: noindex, follow` 를 붙인다(2026-12-19, `web/edge-cache-rules.mjs` — 중복 색인 방지)
- 캐시 키: `https://edge-cache.internal/{배포 버전}{경로}` — 배포가 바뀌면 새 키라 **묵은 화면이 나오지 않는다**
- TTL: 엣지 1시간(`s-maxage=3600`), 브라우저 5분(`max-age=300`)

응답 헤더 `X-Edge-Cache: HIT|MISS` 로 확인할 수 있다.

## 확인

```bash
curl -sI https://edu.mmooaa.com/ | grep -i "x-edge-cache\|cache-control"
curl -s -o /dev/null -w "%{time_starttransfer}\n" https://edu.mmooaa.com/   # 두 번째부터 0.1초 안팎
```

## 되돌리기

`wrangler.jsonc` 의 `main` 을 `.open-next/worker.js` 로 되돌리면 원래(Worker 가 R2 에서 읽는) 동작이다.
`edge-cache.mjs` 는 남겨 두어도 쓰이지 않는다.
