import type { SafetyNote as SafetyNoteData } from "@/lib/phase3/types";

type SafetyNoteProps = {
  note: SafetyNoteData;
  /** A disclosure that opens on request (the standing note), or the text shown at once (the head note). */
  collapsed?: boolean;
  className?: string;
};

/**
 * One of the two static safety notes of `GET /safety-info` (docs/SAFETY_AND_LANGUAGE.md "Static
 * safety notes"): the API's title and text, rendered verbatim. Not triggered by a score or a
 * rating, and never reworded here. Neutral ink on the page, no alarm colour.
 */
export function SafetyNote({ note, collapsed = false, className }: SafetyNoteProps) {
  if (collapsed) {
    return (
      <details className={`app-disclosure text-sm ${className ?? ""}`} data-testid={`safety-note-${note.id}`}>
        {/* An explicit tab stop: the sheet's focus trap (`Sheet` FOCUSABLE) lists `[tabindex]` but not `summary`, and would otherwise wrap past it. */}
        <summary tabIndex={0} className="flex min-h-11 cursor-pointer items-center font-medium">
          {note.title}
        </summary>
        <p className="pb-2 text-muted" data-testid="safety-note-text">
          {note.text}
        </p>
      </details>
    );
  }
  return (
    <div role="note" aria-label={note.title} className={`flex flex-col gap-1 border-l-2 border-border pl-3 text-sm ${className ?? ""}`} data-testid={`safety-note-${note.id}`}>
      <p className="font-semibold">{note.title}</p>
      <p data-testid="safety-note-text">{note.text}</p>
    </div>
  );
}
