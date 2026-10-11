import { forwardRef } from "react";
import type { CoachAskResponse } from "@/lib/api/types";
import { AI_NOTE, ANSWER_HEADING, SOURCES_LABEL, YOU_ASKED } from "@/lib/ask/copy";
import { cn } from "@/lib/cn";
import { CitationChip } from "./CitationChip";
import { HelplineText } from "./HelplineText";

type AnswerViewProps = {
  question: string;
  response: CoachAskResponse;
};

/**
 * Zamor's answer (docs/COACH_QA.md): answered paragraphs with their source chips; the fixed
 * not-in-data, fallback and redirect texts without chips. A crisis or wellbeing redirect is shown
 * prominently in calm colours (never alarm red). The API's text is rendered verbatim; in redirect
 * texts the helpline numbers are tappable links (`HelplineText`).
 */
export const AnswerView = forwardRef<HTMLHeadingElement, AnswerViewProps>(function AnswerView({ question, response }, ref) {
  const { answer, citations } = response;
  const answered = answer.status === "answered";
  const redirected = answer.status === "redirected";
  const crisis = redirected && answer.redirect_kind === "crisis";
  const wellbeing = redirected && answer.redirect_kind === "wellbeing";
  const calm = crisis || wellbeing;

  return (
    <section aria-labelledby="answer-heading" className="flex flex-col gap-3" data-testid="answer" data-status={answer.status} data-redirect={answer.redirect_kind ?? undefined}>
      <div className="flex flex-col gap-1 self-end rounded-card bg-primary px-4 py-2 text-primary-foreground">
        <span className="text-xs font-semibold opacity-90">{YOU_ASKED}</span>
        <p className="text-sm">{question}</p>
      </div>
      <h2 id="answer-heading" ref={ref} tabIndex={-1} className="text-lg font-bold">
        {ANSWER_HEADING}
      </h2>
      <div
        className={cn(
          "flex flex-col gap-3 rounded-card p-4",
          calm ? "border-2 border-primary bg-primary-soft text-base font-medium" : "bg-surface shadow-card text-sm",
        )}
        data-testid={crisis ? "crisis-text" : wellbeing ? "wellbeing-text" : "answer-body"}
      >
        {answer.paragraphs.map((paragraph, index) => {
          const cited = answered ? (paragraph.citations ?? []).map((id) => citations[id]).filter((c) => c !== undefined) : [];
          return (
            <div key={`${String(index)}-${paragraph.text.slice(0, 16)}`} className="flex flex-col gap-2">
              {redirected ? <HelplineText text={paragraph.text} /> : <p>{paragraph.text}</p>}
              {cited.length > 0 ? (
                <ul aria-label={SOURCES_LABEL} className="flex flex-wrap gap-2">
                  {cited.map((citation, citationIndex) => (
                    <li key={`${citation.kind}-${citation.ref ?? citation.label}-${String(citationIndex)}`}>
                      <CitationChip citation={citation} />
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          );
        })}
      </div>
      {answered ? <p className="text-xs text-muted">{AI_NOTE}</p> : null}
    </section>
  );
});
