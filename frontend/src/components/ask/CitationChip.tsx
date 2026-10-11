import Link from "next/link";
import type { CitationOut } from "@/lib/api/types";
import { citationText } from "@/lib/ask/copy";
import { formatDate } from "@/lib/format";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
const WEEK_KINDS: ReadonlySet<CitationOut["kind"]> = new Set(["week_summary", "wellness_week", "soreness_week"]);
const SESSION_KINDS: ReadonlySet<CitationOut["kind"]> = new Set(["session", "match"]);

/** Where a cited fact links: the session (session and match facts) or the week's Trends view. */
export function citationHref(citation: CitationOut): string | null {
  const ref = citation.ref;
  if (!ref) return null;
  if (SESSION_KINDS.has(citation.kind) && UUID.test(ref)) return `/sessions/${ref}`;
  if (WEEK_KINDS.has(citation.kind) && ISO_DATE.test(ref)) return `/trends?start=${ref}`;
  return null;
}

const CHIP = "inline-flex min-h-11 items-center rounded-chip border border-border bg-surface px-3 py-1.5 text-sm";

/** One source of an answer paragraph (docs/API.md "Ask Zamor": `citations` resolve every cited id). */
export function CitationChip({ citation }: { citation: CitationOut }) {
  const text = citationText(citation, formatDate);
  const href = citationHref(citation);
  if (href) {
    return (
      <Link href={href} className={`${CHIP} font-semibold text-primary hover:bg-primary-soft`} data-testid="citation-chip">
        {text}
        <span aria-hidden="true">&nbsp;›</span>
      </Link>
    );
  }
  return (
    <span className={`${CHIP} text-foreground`} data-testid="citation-chip">
      {text}
    </span>
  );
}
