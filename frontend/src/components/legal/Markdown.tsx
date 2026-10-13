import Link from "next/link";
import type { ReactNode } from "react";
import type { Block, Inline } from "@/lib/legal/markdown";

const LINK_CLASS = "font-semibold text-primary underline underline-offset-2";

function renderInline(nodes: readonly Inline[], keyPrefix: string): ReactNode[] {
  return nodes.map((node, index) => {
    const key = `${keyPrefix}-${String(index)}`;
    switch (node.kind) {
      case "text":
        return node.text;
      case "strong":
        return <strong key={key}>{renderInline(node.children, key)}</strong>;
      case "em":
        return <em key={key}>{renderInline(node.children, key)}</em>;
      case "code":
        return (
          <code key={key} className="rounded bg-surface-muted px-1 text-[0.9em]">
            {node.text}
          </code>
        );
      case "link":
        if (node.href.startsWith("/") || node.href.startsWith("#")) {
          return (
            <Link key={key} href={node.href} className={LINK_CLASS}>
              {renderInline(node.children, key)}
            </Link>
          );
        }
        return (
          <a
            key={key}
            href={node.href}
            className={LINK_CLASS}
            rel={node.href.startsWith("mailto:") ? undefined : "noopener noreferrer"}
          >
            {renderInline(node.children, key)}
          </a>
        );
    }
  });
}

const HEADING_CLASS: Record<number, string> = {
  2: "mt-6 text-xl font-bold tracking-tight",
  3: "mt-5 text-lg font-bold",
  4: "mt-4 text-base font-bold",
  5: "mt-4 text-sm font-bold",
  6: "mt-4 text-sm font-semibold",
};

type MarkdownProps = {
  blocks: readonly Block[];
  /**
   * Added to every heading level so the document nests under the page's `<h1>` (a Markdown `#`
   * becomes `<h2>` with the default 1). Clamped to `<h2>`..`<h6>`: the page owns the only h1.
   */
  headingOffset?: number;
};

/** Renders parsed Markdown (`@/lib/legal/markdown`) as semantic HTML elements; never raw HTML. */
export function Markdown({ blocks, headingOffset = 1 }: MarkdownProps) {
  return <>{blocks.map((block, index) => renderBlock(block, `b${String(index)}`, headingOffset))}</>;
}

function renderBlock(block: Block, key: string, headingOffset: number): ReactNode {
  switch (block.kind) {
    case "heading": {
      const level = Math.min(6, Math.max(2, block.level + headingOffset));
      const Tag = `h${String(level)}` as "h2" | "h3" | "h4" | "h5" | "h6";
      return (
        <Tag key={key} className={HEADING_CLASS[level]}>
          {renderInline(block.children, key)}
        </Tag>
      );
    }
    case "paragraph":
      return (
        <p key={key} className="mt-3 text-[15px] leading-relaxed">
          {renderInline(block.children, key)}
        </p>
      );
    case "list": {
      const items = block.items.map((item, index) => (
        <li key={`${key}-${String(index)}`} className="mt-1">
          {renderInline(item, `${key}-${String(index)}`)}
        </li>
      ));
      return block.ordered ? (
        <ol key={key} start={block.start} className="mt-3 list-decimal pl-6 text-[15px] leading-relaxed">
          {items}
        </ol>
      ) : (
        <ul key={key} className="mt-3 list-disc pl-6 text-[15px] leading-relaxed">
          {items}
        </ul>
      );
    }
    case "quote":
      return (
        <blockquote key={key} className="mt-3 border-l-4 border-border pl-4 text-muted">
          {block.children.map((child, index) => renderBlock(child, `${key}-${String(index)}`, headingOffset))}
        </blockquote>
      );
    case "rule":
      return <hr key={key} className="my-6 border-border" />;
    case "code":
      return (
        <pre key={key} className="mt-3 overflow-x-auto rounded-lg bg-surface-muted p-3 text-sm">
          <code>{block.text}</code>
        </pre>
      );
  }
}
