"use client";

import Link from "next/link";
import { Button } from "@/components/ui";
import type { ExplainContent } from "@/lib/load/explain";
import { confidenceWord, describeUnmappedReason, formatAu } from "@/lib/load/format";
import { dayShort } from "@/lib/load/week";
import { ConfidenceOrUnknown } from "./LoadStat";
import { Sheet } from "./Sheet";

type ExplainPanelProps = {
  open: boolean;
  content: ExplainContent | null;
  onClose: () => void;
};

export const EXPLAIN_TITLE = "How was this calculated?";

function Heading({ children }: { children: string }) {
  return <h3 className="text-xs font-semibold tracking-wide text-muted uppercase">{children}</h3>;
}

/**
 * The "How was this calculated?" sheet (AC2.4): what the number means, the rule, the activities
 * and the factors behind them, the sessions behind a weekly number, the assumptions, what was
 * left out, and the rule-set versions.
 */
export function ExplainPanel({ open, content, onClose }: ExplainPanelProps) {
  if (!content) return null;
  return (
    <Sheet open={open} title={EXPLAIN_TITLE} onClose={onClose}>
      <div className="flex flex-col gap-4 text-sm" data-testid="explain-panel">
        <div className="flex flex-col gap-1">
          <p className="text-base font-semibold">{content.subject}</p>
          <p className="text-muted">{content.summary}</p>
          <div className="mt-1 flex flex-wrap items-center gap-1.5">
            <span className="text-muted">Overall:</span>
            <ConfidenceOrUnknown value={content.confidence} />
          </div>
        </div>

        <section className="flex flex-col gap-1">
          <Heading>The rule</Heading>
          <ol className="list-decimal pl-5">
            {content.formula.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ol>
          {content.formulaRaw ? (
            <p className="mt-1 text-xs text-muted">
              Engine formula:{" "}
              <code className="rounded bg-surface-muted px-1 py-0.5 break-words" data-testid="explain-formula">
                {content.formulaRaw}
              </code>
            </p>
          ) : null}
        </section>

        {content.activities.length > 0 ? (
          <section className="flex flex-col gap-2">
            <Heading>Activities</Heading>
            <ul className="flex flex-col gap-2">
              {content.activities.map((activity) => (
                <li key={activity.key} className="rounded-lg border border-border px-3 py-2">
                  <p className="font-semibold">{activity.nameRaw}</p>
                  {activity.unmappedReason ? (
                    <p className="text-muted">
                      Not matched:{" "}
                      {activity.unmappedReasonCode
                        ? describeUnmappedReason(activity.unmappedReasonCode, activity.unmappedReason)
                        : activity.unmappedReason}
                    </p>
                  ) : activity.mappedName && activity.mappedName !== activity.nameRaw ? (
                    <p className="text-muted">Matched to {activity.mappedName}</p>
                  ) : null}
                  {activity.factorLines.length > 0 ? (
                    <ul className="mt-1 list-disc pl-4">
                      {activity.factorLines.map((line) => (
                        <li key={line}>{line}</li>
                      ))}
                    </ul>
                  ) : null}
                  {activity.estimateNotes.length > 0 ? (
                    <ul className="mt-1 flex flex-col gap-0.5 text-xs" aria-label="Expert estimates" data-testid="explain-estimate-notes">
                      {activity.estimateNotes.map((line) => (
                        <li key={line}>{line}</li>
                      ))}
                    </ul>
                  ) : null}
                  {activity.regionLines.length > 0 ? (
                    <p className="mt-1 text-xs text-muted">
                      Regions: {activity.regionLines.join("; ")}
                    </p>
                  ) : null}
                  {activity.assumptions.length > 0 ? (
                    <div className="mt-1">
                      <p className="text-xs font-semibold text-muted">Assumptions</p>
                      <ul className="list-disc pl-4 text-xs">
                        {activity.assumptions.map((assumption) => (
                          <li key={assumption}>{assumption}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        {content.sessions.length > 0 ? (
          <section className="flex flex-col gap-2">
            <Heading>Sessions this week</Heading>
            <ul className="flex flex-col gap-1" aria-label="Sessions this week">
              {content.sessions.map((session) => (
                <li
                  key={session.id}
                  className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 rounded-lg border border-border px-3 py-2"
                >
                  <Link
                    href={session.href}
                    className="inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline"
                  >
                    {dayShort(session.date)} · {session.sport}
                  </Link>
                  <span className="text-muted">
                    {formatAu(session.load)} estimated · {confidenceWord(session.confidence)} · {session.source}
                    {session.stale ? " · older rule set" : ""}
                    {session.unmapped > 0 ? ` · ${String(session.unmapped)} not matched` : ""}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        <section className="flex flex-col gap-1">
          <Heading>Assumptions</Heading>
          {content.assumptions.length === 0 ? (
            <p className="text-muted">None.</p>
          ) : (
            <ul className="list-disc pl-5">
              {content.assumptions.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          )}
        </section>

        {content.unmapped.length > 0 ? (
          <section className="flex flex-col gap-1">
            <Heading>Not included</Heading>
            <ul className="list-disc pl-5">
              {content.unmapped.map((item) => (
                <li key={`${item.name}-${item.reasonCode}`}>
                  <span className="font-medium">{item.name}</span>:{" "}
                  <span>{describeUnmappedReason(item.reasonCode, item.reason)}</span>
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        <section className="flex flex-col gap-1">
          <Heading>Rule set</Heading>
          <p className="text-muted" data-testid="explain-versions">
            Knowledge base version {content.kbVersion} · Engine version {content.engineVersion}
          </p>
          <p className="text-xs text-muted">
            All values are relative estimates in arbitrary units (AU), not measurements.
          </p>
        </section>

        <Button variant="secondary" fullWidth onClick={onClose}>
          Done
        </Button>
      </div>
    </Sheet>
  );
}
