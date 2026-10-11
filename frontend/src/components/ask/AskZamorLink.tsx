import Link from "next/link";
import { ASK_LINK, ASK_LINK_HINT } from "@/lib/ask/copy";

/** The way into Ask Zamor from Today and You: one neutral 44px row. */
export function AskZamorLink() {
  return (
    <Link
      href="/ask"
      className="flex min-h-11 items-center justify-between gap-2 rounded-card bg-surface px-4 py-3 text-sm shadow-card hover:bg-surface-muted"
      data-testid="ask-zamor-link"
    >
      <span className="flex flex-col">
        <span className="font-semibold">{ASK_LINK}</span>
        <span className="text-muted">{ASK_LINK_HINT}</span>
      </span>
      <span aria-hidden="true">›</span>
    </Link>
  );
}
