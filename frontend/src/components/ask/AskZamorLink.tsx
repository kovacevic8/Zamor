import Link from "next/link";
import { ASK_LINK } from "@/lib/ask/copy";
import { WaveGlyph } from "./AssistantWave";

/** The way into Ask Zamor from Today and You: one list item row. */
export function AskZamorLink() {
  return (
    <Link
      href="/ask"
      className="app-item"
      data-testid="ask-zamor-link"
    >
      <span className="app-item-icon">
        <WaveGlyph />
      </span>
      <span className="app-item-title min-w-0 flex-1 font-medium">{ASK_LINK}</span>
      <svg className="app-chevron" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
        <path d="M6 3l5 5-5 5" />
      </svg>
    </Link>
  );
}
