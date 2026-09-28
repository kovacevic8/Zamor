"use client";

import { useId } from "react";
import { Button, Card, Chip, ErrorMessage, Spinner } from "@/components/ui";
import type { ClarificationQuestion } from "@/lib/api/types";

type ClarificationCardProps = {
  clarification: ClarificationQuestion;
  /** The option tapped last; stays selected until the re-parsed draft arrives. */
  selected: string | null;
  reparsing: boolean;
  error?: string | null;
  onAnswer: (option: string) => void;
  onSkip: () => void;
};

/** The parser's one question, as tappable options. Answering is optional. */
export function ClarificationCard({
  clarification,
  selected,
  reparsing,
  error,
  onAnswer,
  onSkip,
}: ClarificationCardProps) {
  const headingId = useId();
  return (
    <Card as="section" aria-labelledby={headingId} className="border-primary">
      <p className="text-xs font-semibold tracking-wide text-muted uppercase">One quick question</p>
      <h2 id={headingId} className="mt-1 text-base font-semibold">
        {clarification.question}
      </h2>
      <p className="mt-1 text-sm text-muted">{clarification.reason}</p>
      <div role="group" aria-label="Your answer" className="mt-3 flex flex-wrap gap-2">
        {clarification.options.map((option) => (
          <Chip
            key={option}
            selected={selected === option}
            disabled={reparsing}
            onClick={() => onAnswer(option)}
          >
            {option}
          </Chip>
        ))}
      </div>
      {reparsing ? (
        <p role="status" className="mt-3 flex items-center gap-2 text-sm text-muted">
          <Spinner size="sm" label="Working" />
          Re-parsing with your answer…
        </p>
      ) : (
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
          <Button variant="ghost" className="px-2 text-sm" onClick={onSkip}>
            Skip for now
          </Button>
          <span className="text-xs text-muted">You can save without answering.</span>
        </div>
      )}
      {error ? <ErrorMessage className="mt-3">{error}</ErrorMessage> : null}
    </Card>
  );
}
