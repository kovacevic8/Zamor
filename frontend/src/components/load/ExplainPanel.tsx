"use client";

import Link from "next/link";
import { Button, SourceBadge } from "@/components/ui";
import type { ExplainContent } from "@/lib/load/explain";
import { confidenceWord, describeUnmappedReason, formatAiEstimatedCount, formatAu } from "@/lib/load/format";
import { dayShort } from "@/lib/load/week";
import { ConfidenceOrUnknown } from "./LoadStat";
import { ScienceLink } from "./ScienceLink";
import { Sheet } from "./Sheet";

type ExplainPanelProps = {
  open: boolean;
  content: ExplainContent | null;
  onClose: () => void;
};

export const EXPLAIN_TITLE = "How was this calculated?";
export const TECHNICAL_HEADING = "Technical detail";
export const CONFIDENCE_VALUE_LABEL = "Confidence value";
export const DETAILS_HEADING = "Details";
/** Over the regions of an AI-estimated activity: level (n of 5), checked value and confidence. */
export const AI_REGIONS_HEADING = "Regions (level 1 to 5)";
/** Names the list of levels the AI comparison moved on a table activity. */
export const AI_CHANGED_LEVELS_LABEL = "Levels changed";

function Heading({ children }: { children: string }) {
  return <h3 className="text-xs font-semibold tracking-wide text-muted uppercase">{children}</h3>;
}

/**
 * The "How was this calculated?" sheet (AC2.4): what the number means and its rule in two short
 * lines, then data only: the activities and the factors behind them (with what the parser
 * assumed), the sessions behind a weekly number, what was left out, the confidence value and
 * the rule-set versions. It ends with the link to the Science page, which holds the method.
 */
export function ExplainPanel({ open, content, onClose }: ExplainPanelProps) {
  if (!content) return null;
  return (
    <Sheet open={open} title={EXPLAIN_TITLE} onClose={onClose}>
      <div className="flex flex-col gap-4 text-sm" data-testid="explain-panel">
        <div className="flex flex-col gap-1">
          <p className="text-base font-semibold">{content.subject}</p>
          <p className="text-muted">{content.summary}</p>
          <p data-testid="explain-rule">{content.rule}</p>
          {content.formulaRaw ? (
            <p className="text-xs text-muted">
              Engine formula:{" "}
              <code className="rounded bg-surface-muted px-1 py-0.5 break-words" data-testid="explain-formula">
                {content.formulaRaw}
              </code>
            </p>
          ) : null}
        </div>

        {content.activities.length > 0 ? (
          <section className="flex flex-col gap-2">
            <Heading>Activities</Heading>
            <ul className="flex flex-col gap-2">
              {content.activities.map((activity) => (
                <li key={activity.key} className="rounded-lg border border-border px-3 py-2">
                  <p className="font-semibold">{activity.nameRaw}</p>
                  {activity.ai ? (
                    <div className="flex flex-col gap-1" data-testid="explain-ai-estimate">
                      <div>
                        <SourceBadge source={activity.ai.source} />
                      </div>
                      <p className="text-muted">
                        {activity.ai.note} {activity.ai.samples}
                      </p>
                    </div>
                  ) : activity.aiStateText ? (
                    <p className="text-muted" data-testid="explain-ai-state">
                      {activity.aiStateText}
                    </p>
                  ) : activity.unmappedReason ? (
                    <p className="text-muted">
                      Not matched:{" "}
                      {activity.unmappedReasonCode
                        ? describeUnmappedReason(activity.unmappedReasonCode, activity.unmappedReason)
                        : activity.unmappedReason}
                    </p>
                  ) : activity.mappedName && activity.mappedName !== activity.nameRaw ? (
                    <p className="text-muted">Matched to {activity.mappedName}</p>
                  ) : null}
                  {activity.aiAdjustment ? (
                    <div className="mt-1 flex flex-col gap-1" data-testid="explain-ai-adjustment">
                      {activity.aiAdjustment.source ? (
                        <div>
                          <SourceBadge source={activity.aiAdjustment.source} />
                        </div>
                      ) : null}
                      <p className="text-muted">
                        {activity.aiAdjustment.note}
                        {activity.aiAdjustment.samples ? ` ${activity.aiAdjustment.samples}` : ""}
                      </p>
                      {activity.aiAdjustment.changedLines.length > 0 ? (
                        <ul className="list-disc pl-4 text-xs" aria-label={AI_CHANGED_LEVELS_LABEL}>
                          {activity.aiAdjustment.changedLines.map((line) => (
                            <li key={line}>{line}</li>
                          ))}
                        </ul>
                      ) : null}
                    </div>
                  ) : null}
                  {activity.factorLines.length > 0 ? (
                    <ul className="mt-1 list-disc pl-4">
                      {activity.factorLines.map((line) => (
                        <li key={line}>{line}</li>
                      ))}
                    </ul>
                  ) : null}
                  {activity.ai && activity.ai.levelLines.length > 0 ? (
                    <div className="mt-1">
                      <p className="text-xs font-semibold text-muted">{AI_REGIONS_HEADING}</p>
                      <ul className="list-disc pl-4 text-xs" aria-label={AI_REGIONS_HEADING}>
                        {activity.ai.levelLines.map((line) => (
                          <li key={line}>{line}</li>
                        ))}
                      </ul>
                    </div>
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
                    {session.load === null ? "Not counted" : formatAu(session.load)} · region estimates: {confidenceWord(session.confidence)} · {session.source}
                    {session.stale ? " · older rule set" : ""}
                    {session.aiEstimated ? ` · ${formatAiEstimatedCount(session.aiEstimated)}` : ""}
                    {session.unmapped > 0 ? ` · ${String(session.unmapped)} not matched` : ""}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        {content.facts.length > 0 ? (
          <section className="flex flex-col gap-1">
            <Heading>{DETAILS_HEADING}</Heading>
            <ul className="list-disc pl-5" data-testid="explain-facts">
              {content.facts.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </section>
        ) : null}

        {content.unmapped.length > 0 ? (
          <section className="flex flex-col gap-1">
            <Heading>Not included</Heading>
            <ul className="list-disc pl-5">
              {content.unmapped.map((item) => (
                <li key={`${item.name}-${item.reasonCode}`}>
                  <span className="font-medium">{item.name}</span>:{" "}
                  <span>{item.text ?? describeUnmappedReason(item.reasonCode, item.reason)}</span>
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        <section className="flex flex-col gap-1" data-testid="explain-technical">
          <Heading>{TECHNICAL_HEADING}</Heading>
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-muted">{CONFIDENCE_VALUE_LABEL}{content.confidenceLabel ? ` (${content.confidenceLabel.toLowerCase()})` : ""}:</span>
            <ConfidenceOrUnknown value={content.confidence} />
          </div>
        </section>

        <section className="flex flex-col gap-1">
          <Heading>Rule set</Heading>
          <p className="text-muted" data-testid="explain-versions">
            Knowledge base version {content.kbVersion} · Engine version {content.engineVersion}
          </p>
        </section>

        <ScienceLink anchor={content.scienceAnchor} />

        <Button variant="secondary" fullWidth onClick={onClose}>
          Done
        </Button>
      </div>
    </Sheet>
  );
}
