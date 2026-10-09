"use client";

import { Button } from "@/components/ui";
import type { ExplainContent } from "@/lib/load/explain";
import { describeUnmappedReason } from "@/lib/load/format";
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
 * and the factors behind them, the assumptions, what was left out, and the rule-set versions.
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
                      Not matched: {describeUnmappedReason(activity.unmappedReason)}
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
                <li key={`${item.name}-${item.reason}`}>
                  <span className="font-medium">{item.name}</span>:{" "}
                  <span title={item.reason}>{describeUnmappedReason(item.reason)}</span>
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
