/**
 * 첨부 원문 덤프 판별 — 이미 DB에 들어간 글의 본문이 "첨부 글자를 그대로 올린" 모양인지 본다.
 *
 * 파이프라인(pipeline/quality.body_problems)이 새 본문을 만들 때 같은 기준으로 막지만, 이미 공개된 글은
 * 다음 수집·재가공 전까지 옛 본문을 들고 있다. 화면은 그런 본문을 펼쳐 보여 주지 않고,
 * 해설(한눈에 보기·체크리스트·서류·함정)과 접어 둔 원문 발췌로 대신한다(2026-12-05).
 *
 * 기준은 파이프라인과 같다 — 한 문단 800자 이상 · 목차 점선(····) · 쪽 번호(- 12 -) · 파일명 머리([….hwp]).
 */

export const DUMP_PARAGRAPH_CHARS = 800;

const DOTS = /(?:[·ㆍ‧•]\s*){3,}/;
const PAGE_MARK = /(?:^|\n)\s*-\s*\d{1,4}\s*-\s*(?:\n|$)/;
const FILE_NAME = /\[[^\]\n]{0,120}\.(?:hwp|hwpx|hml|pdf|docx?|xlsx?|pptx?)\]/i;

/** HTML → 문단 글 목록 (태그를 지우고 블록 경계에서 나눈다) */
function paragraphs(html: string): string[] {
  return html
    .replace(/<(?:p|div|li|h[1-6]|section|br)\b[^>]*>/gi, "\n")
    .replace(/<[^>]+>/g, "")
    .split("\n")
    .map((line) => line.replace(/[ \t\u00a0]+/g, " ").trim())
    .filter(Boolean);
}

/**
 * 본문이 첨부 원문 덤프인가.
 * 정리된 본문(제목·불릿·짧은 문단)은 false, 첨부 글자를 문단 나눔 없이 올린 본문은 true.
 */
export function isAttachmentDump(html: string | null | undefined): boolean {
  const raw = (html ?? "").trim();
  if (!raw) return false;
  const body = raw.replace(/<[^>]+>/g, "\n");
  if (DOTS.test(body) || PAGE_MARK.test(body) || FILE_NAME.test(body)) return true;
  const longest = paragraphs(raw).reduce((max, part) => Math.max(max, part.length), 0);
  return longest >= DUMP_PARAGRAPH_CHARS;
}

// ── 옛 본문(첨부 덤프)을 화면용으로 다시 정리 ─────────────────
// 파이프라인이 새 본문을 만들기 전까지 DB 에 남아 있는 옛 글은, 그대로 펼치면 목차·쪽번호·표 조각이
// 한 덩어리로 보인다. 여기서 파일명·목차·쪽번호를 걷어내고 제목/불릿/문단으로 나눠 1,500자에서 끊는다
// (파이프라인 pipeline/plain.display_blocks 와 같은 규칙, 화면용 축소판).

const FILE_HEAD = /^[\[(<]?\s*[^\[\]()<>]{0,120}\.(?:hwp|hwpx|hml|pdf|docx?|xlsx?|pptx?|zip|alz)\s*[\]()>]?$/i;
const FILE_INLINE = /\[{1,2}.{0,160}?\.(?:hwpx|hwp|hml|pdf|docx?|xlsx?|pptx?|zip|alz)\]{1,2}/gi;
const TOC_HEADING = /^[=\[\](<>\s]*(?:차\s*례|목\s*차)[=\[\])<>\s]*$/;
// 문장 뒤에 붙은 목차 표제(`… 계획 (노사협력과) = 목 차 =`) — 그 앞까지는 본문, 뒤부터는 목차
const TOC_HEADING_INLINE = /(?:^|\s)[=\[]*\s*(?:차\s*례|목\s*차)\s*[=\]]*\s*/;
const TOC_LINE = /(?:[·ㆍ‧•]\s*){3,}|\.(?:\s*\.){4,}|\s\d{1,3}\s*$/;
const PAGE_LINE = /^(?:-\s*\d{1,4}\s*-|\d{1,4}\s*(?:\/|of)\s*\d{1,4}|page\s*\d{1,4})$/i;
const BARE_NO = /^\d{1,3}$/;
const ROMAN = /^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]{1,4}[.)]?$/;
const HEADING = /^(?:[□■▣◈◇●○◎❍◉▤▥▦▧▨▩▶▷►❏❑ㅁ]|[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]{1,4}[.)]?|\d{1,2}[.)]|[가-하][.)])\s*/;
const BULLET = /^(?:[-–—•·∙‣❍○◦◎◇◆□■▸▶▷☞※✓✔]|[①-⑳])\s*/;
const SENTENCE_END = /(?:다|요|함|음|됨|까|죠|습니다|입니다|됩니다|하세요|바랍니다)\s*[.!?]?$/;
const SENTENCE_ANY = /(?:다|요|함|음|됨|까|죠|습니다|입니다|됩니다|하세요|바랍니다)\s*[.!?]?(?:\s|$)/;
const DATE_IN_LINE = /20\d{2}\s*[.\-/년]/;

export const CLEAN_BODY_LIMIT = 1500;
const PARAGRAPH_CHARS = 460;

function escapeHtml(text: string): string {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

/**
 * 한 줄로 붙은 덤프(문단 구분·줄바꿈이 사라진 본문)를 다시 줄로 나눈다.
 * `paragraphs_html` 이 공백을 정리하면서 `\n` 이 사라져, 8,000자가 `<p>` 하나에 들어 있는 글이 있다.
 */
function splitInline(text: string): string[] {
  let value = text.replace(
    /^[\[<]?\s*[^\[\]()<>]{0,140}\.(?:hwp|hwpx|hml|pdf|docx?|xlsx?|pptx?)\s*[\]>]?\s*/i,
    " ",
  );
  // 목차 항목(`Ⅰ. 적용 대상 ········· 1`)은 점선과 쪽번호를 함께 걷어낸다
  value = value.replace(/(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]\s*)?[^·ㆍ]{0,90}?(?:[·ㆍ]\s*){3,}\s*\d{1,3}/g, " ");
  value = value.replace(/(?:^|\s)-\s*\d{1,4}\s*-\s*/g, "\n");
  value = value.replace(/\s{2,}/g, " ").trim();
  value = value.replace(
    /(?=\s(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]{1,3}\s|[❍○□■▶▷※☞]|\d{1,2}\.\s(?=[가-힣])|[-•]\s))/g,
    "\n",
  );
  return value
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

function displayLines(html: string): string[] {
  const raw = html
    .replace(/<(br|\/p|\/div|\/li|\/h[1-6]|\/section)\b[^>]*>/gi, "\n")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'");
  const out: string[] = [];
  let inToc = false;
  const rawLines = raw.split("\n").map((line) => line.trim()).filter(Boolean);
  // 문단 구분이 사라진 한 줄 덤프는 문장·절 표시에서 다시 나눈다
  const lines = rawLines.length < 3 ? splitInline(rawLines.join(" ")) : rawLines;
  for (const rawLine of lines) {
    let line = rawLine.replace(/[ \t\u00a0]+/g, " ").trim();
    if (!line) {
      inToc = false;
      continue;
    }
    if (FILE_HEAD.test(line)) continue;
    // 문장 뒤에 붙은 첨부 파일명(`… 계획 [[붙임2]_….hwpx]`)은 이름이 아니라 표식이다
    line = line.replace(FILE_INLINE, "").replace(/\s{2,}/g, " ").trim();
    if (!line) continue;
    // 한글이 없는 짧은 조각(`29.)`, `(2022)`)은 문장이 아니다
    if (!/[가-힣]/.test(line) && line.length < 25) continue;
    if (TOC_HEADING.test(line)) {
      inToc = true;
      continue;
    }
    const tocAt = line.length < 200 ? TOC_HEADING_INLINE.exec(line) : null;
    if (tocAt && (tocAt.index ?? 0) > 0) {
      inToc = true;
      line = line.slice(0, tocAt.index).trim();
      if (!line) continue;
    }
    // 목차 블록은 점선 줄이거나, 짧은 항목 이름이 이어진다 — 문장·긴 줄이 나오면 끝난다
    if (
      inToc &&
      !TOC_LINE.test(line) &&
      (HEADING.test(line) || BULLET.test(line) || line.length > 30 || /[:：]/.test(line) || SENTENCE_END.test(line))
    ) {
      inToc = false;
    }
    if (TOC_LINE.test(line)) continue;
    if (PAGE_LINE.test(line) || BARE_NO.test(line) || ROMAN.test(line)) continue;
    if (inToc) continue;
    if (line.includes("|")) {
      const cells = line.split("|").map((cell) => cell.trim()).filter(Boolean);
      const first = cells[0] ?? "";
      if (cells.length === 2 && !["구분", "항목", "내용", "비고"].includes(first)) {
        line = `${first}: ${cells[1]}`;
      } else if (first.length >= 8) {
        // 표 행이 문장 뒤에 붙은 경우 — 문장이 있는 첫 칸만 쓴다(나머지는 서류명·제출처 칸)
        line = first;
      } else continue;
    }
    if (out.length && out[out.length - 1] === line) continue;
    out.push(line);
  }
  return out;
}

/** 긴 문단을 문장 경계에서 나눈다 */
function splitLong(paragraph: string): string[] {
  const parts: string[] = [];
  let rest = paragraph.trim();
  while (rest.length > PARAGRAPH_CHARS) {
    let cut = -1;
    const window = rest.slice(0, PARAGRAPH_CHARS + 40);
    const matches = window.matchAll(/(?<=[.!?])\s+/g);
    for (const match of matches) cut = match.index ?? -1;
    if (cut < PARAGRAPH_CHARS / 2) cut = rest.lastIndexOf(" ", PARAGRAPH_CHARS);
    if (cut < PARAGRAPH_CHARS / 2) cut = PARAGRAPH_CHARS;
    parts.push(rest.slice(0, cut).trim());
    rest = rest.slice(cut).trim();
  }
  if (rest) parts.push(rest);
  return parts.filter(Boolean);
}

/**
 * 옛 첨부 덤프 본문 → 화면용 HTML(제목 h3 · 불릿 ul · 문단 p).
 * 내용이 남지 않으면 빈 문자열.
 */
export function cleanAttachmentBody(html: string | null | undefined, limit = CLEAN_BODY_LIMIT): string {
  const lines = displayLines(html ?? "");
  type Block = { kind: "heading" | "bullet" | "para"; text: string };
  const blocks: Block[] = [];
  let buffer: string[] = [];
  const flush = () => {
    if (!buffer.length) return;
    const paragraph = buffer.join(" ").trim();
    buffer = [];
    for (const part of splitLong(paragraph)) blocks.push({ kind: "para", text: part });
  };
  for (const line of lines) {
    const heading = HEADING.test(line);
    const bullet = BULLET.test(line);
    const body = line.replace(HEADING, "").replace(/^[\s:：·.\-–—]+/, "").trim();
    const beforeStart = blocks.length === 0 && buffer.length === 0;
    if (beforeStart && !heading && !bullet && line.length < 20 && !SENTENCE_END.test(line)) continue;
    if (heading && body.length <= 45 && !SENTENCE_END.test(body) && !body.endsWith(":") && !DATE_IN_LINE.test(body) && !body.includes("~")) {
      flush();
      blocks.push({ kind: "heading", text: body });
      continue;
    }
    if (bullet) {
      flush();
      const item = line.replace(BULLET, "").trim();
      if (item.length >= 8 && (/[가-힣]/.test(item) || item.split(/\s+/).length <= 3)) blocks.push({ kind: "bullet", text: item });
      continue;
    }
    buffer.push(heading ? body : line);
    if (buffer.join(" ").length >= PARAGRAPH_CHARS) flush();
  }
  flush();

  // 쪽마다 되풀이되는 제목은 한 번만, 문장 없는 문단(표 조각)은 버린다
  const seen = new Set<string>();
  const kept = blocks.filter((block) => {
    if (block.kind === "heading") {
      if (seen.has(block.text)) return false;
      seen.add(block.text);
    }
    if (block.kind === "para" && block.text.length < 400 && !SENTENCE_ANY.test(block.text)) return false;
    return true;
  });

  const parts: string[] = [];
  let bullets: string[] = [];
  let used = 0;
  const flushBullets = () => {
    if (bullets.length) {
      parts.push(`<ul>${bullets.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`);
      bullets = [];
    }
  };
  for (const block of kept) {
    if (used + block.text.length > limit) {
      const remain = limit - used;
      if (remain >= 80) {
        const cut = block.text.lastIndexOf(" ", remain);
        const text = block.text.slice(0, cut > 0 ? cut : remain).replace(/[ ,·-]+$/, "");
        flushBullets();
        parts.push(`<p>${escapeHtml(text)} …</p>`);
      }
      break;
    }
    if (block.kind === "bullet") {
      bullets.push(block.text);
      used += block.text.length;
      continue;
    }
    flushBullets();
    parts.push(block.kind === "heading" ? `<h3>${escapeHtml(block.text)}</h3>` : `<p>${escapeHtml(block.text)}</p>`);
    used += block.text.length;
  }
  flushBullets();
  return parts.join("\n");
}
