/**
 * A small, allowlisted Markdown parser for the owner-written legal documents (`GET /legal/*`).
 * It produces a tree of plain data that `<Markdown>` renders as React elements, so there is no
 * `dangerouslySetInnerHTML` and no HTML parsing anywhere: raw HTML in the source stays literal
 * text, and React escapes it. CSP-compatible (no inline styles or scripts).
 *
 * Supported: ATX headings (`#`..`######`), paragraphs, `-`/`*`/`+` and `1.` lists (one level;
 * deeper items are flattened), `>` quotes, `---` rules, fenced code blocks, and inline `**bold**`,
 * `*italic*` / `_italic_`, `` `code` ``, `[text](url)` and backslash escapes. Links are kept only
 * for `https:`, `http:`, `mailto:`, same-site paths (`/...`) and fragments (`#...`); any other
 * target (e.g. `javascript:`) renders as its text without a link.
 */

export type Inline =
  | { kind: "text"; text: string }
  | { kind: "strong"; children: Inline[] }
  | { kind: "em"; children: Inline[] }
  | { kind: "code"; text: string }
  | { kind: "link"; href: string; children: Inline[] };

export type Block =
  | { kind: "heading"; level: 1 | 2 | 3 | 4 | 5 | 6; children: Inline[] }
  | { kind: "paragraph"; children: Inline[] }
  | { kind: "list"; ordered: boolean; start: number; items: Inline[][] }
  | { kind: "quote"; children: Block[] }
  | { kind: "rule" }
  | { kind: "code"; text: string };

/** The link target when it is on the allowlist, else null. */
export function safeHref(raw: string): string | null {
  const href = raw.trim();
  if (href.length === 0 || /[\s<>"']/.test(href)) return null;
  // Browsers read "\" as "/" in URLs, so "/\evil.example" or "\\evil.example" would leave the site.
  if (href.includes("\\")) return null;
  if (href.startsWith("#")) return href;
  if (href.startsWith("/") && !href.startsWith("//")) return href;
  if (/^(https?:\/\/|mailto:)/i.test(href)) return href;
  return null;
}

const ESCAPABLE = new Set("\\`*_{}[]()#+-.!>|~".split(""));

/** Index of the next unescaped `marker` at or after `from`, or -1. */
function findClosing(source: string, marker: string, from: number): number {
  let i = from;
  while (i < source.length) {
    if (source[i] === "\\") {
      i += 2;
      continue;
    }
    if (source.startsWith(marker, i)) return i;
    i += 1;
  }
  return -1;
}

/** Index of the `)` that closes a link target starting at `from` (balanced parentheses), or -1. */
function closingParen(source: string, from: number): number {
  let depth = 0;
  for (let i = from; i < source.length; i += 1) {
    if (source[i] === "(") depth += 1;
    else if (source[i] === ")") {
      if (depth === 0) return i;
      depth -= 1;
    }
  }
  return -1;
}

export function parseInline(source: string): Inline[] {
  const out: Inline[] = [];
  let text = "";
  const flush = () => {
    if (text.length > 0) out.push({ kind: "text", text });
    text = "";
  };
  let i = 0;
  while (i < source.length) {
    const ch = source[i]!;
    if (ch === "\\" && i + 1 < source.length && ESCAPABLE.has(source[i + 1]!)) {
      text += source[i + 1];
      i += 2;
      continue;
    }
    if (ch === "`") {
      const end = source.indexOf("`", i + 1);
      if (end > i + 1) {
        flush();
        out.push({ kind: "code", text: source.slice(i + 1, end) });
        i = end + 1;
        continue;
      }
    }
    if ((ch === "*" || ch === "_") && source[i + 1] === ch) {
      const marker = ch + ch;
      const end = findClosing(source, marker, i + 2);
      if (end > i + 2) {
        flush();
        out.push({ kind: "strong", children: parseInline(source.slice(i + 2, end)) });
        i = end + 2;
        continue;
      }
    }
    if (ch === "*" || ch === "_") {
      // `_` inside a word (snake_case, emails) is literal.
      const prev = i > 0 ? source[i - 1]! : " ";
      const opensWord = ch === "*" || !/[A-Za-z0-9]/.test(prev);
      const end = opensWord ? findClosing(source, ch, i + 1) : -1;
      if (end > i + 1 && source[i + 1] !== " ") {
        flush();
        out.push({ kind: "em", children: parseInline(source.slice(i + 1, end)) });
        i = end + 1;
        continue;
      }
    }
    if (ch === "[") {
      const close = findClosing(source, "]", i + 1);
      if (close > i && source[close + 1] === "(") {
        const end = closingParen(source, close + 2);
        if (end > close) {
          flush();
          const label = parseInline(source.slice(i + 1, close));
          const href = safeHref(source.slice(close + 2, end));
          if (href === null) out.push(...label);
          else out.push({ kind: "link", href, children: label });
          i = end + 1;
          continue;
        }
      }
    }
    text += ch;
    i += 1;
  }
  flush();
  return out;
}

const HEADING = /^(#{1,6})\s+(.*?)\s*#*\s*$/;
const BULLET = /^\s*[-*+]\s+(.*)$/;
const ORDERED = /^\s*(\d{1,9})[.)]\s+(.*)$/;
const RULE = /^\s{0,3}([-*_])(\s*\1){2,}\s*$/;
const FENCE = /^\s{0,3}(```|~~~)/;

export function parseMarkdown(source: string): Block[] {
  const lines = source.replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i]!;
    if (line.trim().length === 0) {
      i += 1;
      continue;
    }
    const fence = FENCE.exec(line);
    if (fence) {
      const body: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i]!.trim().startsWith(fence[1]!)) {
        body.push(lines[i]!);
        i += 1;
      }
      i += 1;
      blocks.push({ kind: "code", text: body.join("\n") });
      continue;
    }
    const heading = HEADING.exec(line);
    if (heading) {
      blocks.push({
        kind: "heading",
        level: heading[1]!.length as 1 | 2 | 3 | 4 | 5 | 6,
        children: parseInline(heading[2]!),
      });
      i += 1;
      continue;
    }
    if (RULE.test(line)) {
      blocks.push({ kind: "rule" });
      i += 1;
      continue;
    }
    if (/^\s{0,3}>/.test(line)) {
      const body: string[] = [];
      while (i < lines.length && /^\s{0,3}>/.test(lines[i]!)) {
        body.push(lines[i]!.replace(/^\s{0,3}>\s?/, ""));
        i += 1;
      }
      blocks.push({ kind: "quote", children: parseMarkdown(body.join("\n")) });
      continue;
    }
    const bullet = BULLET.exec(line);
    const ordered = bullet ? null : ORDERED.exec(line);
    if (bullet || ordered) {
      const isOrdered = ordered !== null;
      const items: string[] = [];
      while (i < lines.length) {
        const current = lines[i]!;
        const match = isOrdered ? ORDERED.exec(current) : BULLET.exec(current);
        if (match) {
          items.push((isOrdered ? match[2] : match[1]) ?? "");
        } else if (current.trim().length > 0 && /^\s+/.test(current) && items.length > 0) {
          // A continuation line (or a deeper item of the other kind) joins the current item.
          items[items.length - 1] += ` ${current.trim().replace(/^([-*+]|\d{1,9}[.)])\s+/, "")}`;
        } else {
          break;
        }
        i += 1;
      }
      blocks.push({
        kind: "list",
        ordered: isOrdered,
        start: ordered ? Number.parseInt(ordered[1]!, 10) : 1,
        items: items.map(parseInline),
      });
      continue;
    }
    const body: string[] = [];
    while (
      i < lines.length &&
      lines[i]!.trim().length > 0 &&
      !HEADING.test(lines[i]!) &&
      !FENCE.test(lines[i]!) &&
      !RULE.test(lines[i]!) &&
      !BULLET.test(lines[i]!) &&
      !ORDERED.test(lines[i]!) &&
      !/^\s{0,3}>/.test(lines[i]!)
    ) {
      body.push(lines[i]!.trim());
      i += 1;
    }
    blocks.push({ kind: "paragraph", children: parseInline(body.join(" ")) });
  }
  return blocks;
}

/** Plain text of inline nodes (for a heading used as the page title). */
export function inlineText(nodes: readonly Inline[]): string {
  return nodes
    .map((node) => (node.kind === "text" || node.kind === "code" ? node.text : inlineText(node.children)))
    .join("");
}
