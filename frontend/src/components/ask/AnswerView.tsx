import { forwardRef } from "react";
import type { CoachAskResponse } from "@/lib/api/types";
import { AI_NOTE, ANSWER_HEADING, SOURCES_LABEL, YOU_ASKED } from "@/lib/ask/copy";
import { cn } from "@/lib/cn";
import { WaveGlyph } from "./AssistantWave";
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
      {/* The question as it was said: large, right-aligned, no bubble. */}
      <div className="flex max-w-[88%] flex-col gap-1 self-end text-right">
        <span className="font-mono text-[10.5px] tracking-[.12em] text-muted uppercase">{YOU_ASKED}</span>
        <p className="text-[22px] leading-7 tracking-[-0.03em] lg:text-[28px] lg:leading-9">{question}</p>
      </div>
      <h2 id="answer-heading" ref={ref} tabIndex={-1} className="flex items-center gap-2.5 text-lg font-bold">
        <WaveGlyph />
        {ANSWER_HEADING}
      </h2>
      <div
        className={cn(
          "flex flex-col gap-3 rounded-card p-4",
          calm ? "bg-primary-soft text-base font-medium" : "px-0 text-[16px] leading-[24px] lg:text-[18px] lg:leading-[28px]",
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
