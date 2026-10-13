import { describe, expect, it } from "vitest";
import { inlineText, parseInline, parseMarkdown, safeHref } from "./markdown";

describe("parseMarkdown", () => {
  it("parses headings, paragraphs, lists, quotes, rules and code", () => {
    const blocks = parseMarkdown(
      [
        "# Title",
        "First line",
        "continues here.",
        "",
        "## Section ##",
        "- one",
        "  still one",
        "* two",
        "",
        "3. three",
        "4. four",
        "",
        "> quoted",
        "",
        "---",
        "```",
        "<b>raw</b>",
        "```",
      ].join("\r\n"),
    );
    expect(blocks.map((b) => b.kind)).toEqual(["heading", "paragraph", "heading", "list", "list", "quote", "rule", "code"]);
    expect(blocks[0]).toEqual({ kind: "heading", level: 1, children: [{ kind: "text", text: "Title" }] });
    expect(blocks[1]).toEqual({ kind: "paragraph", children: [{ kind: "text", text: "First line continues here." }] });
    expect(blocks[2]).toMatchObject({ level: 2, children: [{ kind: "text", text: "Section" }] });
    expect(blocks[3]).toMatchObject({ ordered: false, items: [[{ text: "one still one" }], [{ text: "two" }]] });
    expect(blocks[4]).toMatchObject({ ordered: true, start: 3 });
    expect(blocks[7]).toEqual({ kind: "code", text: "<b>raw</b>" });
  });

  it("keeps raw HTML as literal text", () => {
    expect(parseMarkdown("<script>alert(1)</script>")).toEqual([
      { kind: "paragraph", children: [{ kind: "text", text: "<script>alert(1)</script>" }] },
    ]);
  });
});

describe("parseInline", () => {
  it("parses bold, italic, code, links and escapes", () => {
    const nodes = parseInline("A **bold** and *it* or _it_ with `code`, a [link](https://example.com) and \\*stars\\*.");
    expect(nodes).toEqual([
      { kind: "text", text: "A " },
      { kind: "strong", children: [{ kind: "text", text: "bold" }] },
      { kind: "text", text: " and " },
      { kind: "em", children: [{ kind: "text", text: "it" }] },
      { kind: "text", text: " or " },
      { kind: "em", children: [{ kind: "text", text: "it" }] },
      { kind: "text", text: " with " },
      { kind: "code", text: "code" },
      { kind: "text", text: ", a " },
      { kind: "link", href: "https://example.com", children: [{ kind: "text", text: "link" }] },
      { kind: "text", text: " and *stars*." },
    ]);
  });

  it("drops unsafe link targets but keeps their text, and leaves snake_case alone", () => {
    expect(parseInline("[click](javascript:alert(1))")).toEqual([{ kind: "text", text: "click" }]);
    expect(inlineText(parseInline("[x](data:text/html,hi) some_snake_case name"))).toBe("x some_snake_case name");
    expect(parseInline("2 * 3 = 6")).toEqual([{ kind: "text", text: "2 * 3 = 6" }]);
  });
});

describe("safeHref", () => {
  it.each([
    ["https://zamor.app/x", "https://zamor.app/x"],
    ["http://example.com", "http://example.com"],
    ["mailto:privacy@example.com", "mailto:privacy@example.com"],
    ["/terms", "/terms"],
    ["#contact", "#contact"],
    ["javascript:alert(1)", null],
    ["JaVaScRiPt:alert(1)", null],
    ["data:text/html,hi", null],
    ["//evil.example", null],
    ["vbscript:x", null],
    ["https://a b", null],
    // Backslashes count as slashes in browsers: these would leave the site.
    ["/\\evil.example", null],
    ["\\\\evil.example", null],
    ["\\evil.example", null],
    ["https://zamor.app\\@evil.example", null],
  ])("%s -> %s", (input, expected) => {
    expect(safeHref(input)).toBe(expected);
  });
});
