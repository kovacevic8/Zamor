"use client";

import Link from "next/link";
import { useState } from "react";
import { Button, ErrorMessage, Spinner } from "@/components/ui";
import { explainWeekStat, type WeekStatKey } from "@/lib/load/explain";
import { formatAu, formatSessionCount } from "@/lib/load/format";
import { useRecompute, useWeeklyLoad } from "@/lib/load/hooks";
import { useWeekStart } from "@/lib/load/useWeekStart";
import { dayShort } from "@/lib/load/week";
import { ExplainPanel } from "./ExplainPanel";
import { StaleNotice } from "./StaleNotice";
import { WeekSelector } from "./WeekSelector";
import { WeekStrip } from "./WeekStrip";
import { WeekSummary } from "./WeekSummary";

/** /week: the 7-day strip, weekly totals and comparisons, with "How was this calculated?". */
export function WeekScreen() {
  const start = useWeekStart();
  const { data, loading, error, reload } = useWeeklyLoad(start);
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [explainStat, setExplainStat] = useState<WeekStatKey | null>(null);
  const { recomputing, error: recomputeError, recompute } = useRecompute(reload);

  const day = data?.days.find((candidate) => candidate.date === selectedDay) ?? null;

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-2xl font-bold tracking-tight">Week</h1>
      {start ? <WeekSelector start={start} basePath="/week" /> : null}

      {loading || start === null ? (
        <div className="flex justify-center py-10">
          <Spinner label="Fetching this week" />
        </div>
      ) : null}

      {error ? (
        <div className="flex flex-col gap-3">
          <ErrorMessage>{error}</ErrorMessage>
          <Button variant="secondary" onClick={reload}>
            Try again
          </Button>
        </div>
      ) : null}

      {data && !loading && !error ? (
        <>
          <StaleNotice
            count={data.stale_estimates}
            onRecompute={recompute}
            recomputing={recomputing}
            error={recomputeError}
          />

          <section aria-labelledby="week-days-heading" className="flex flex-col gap-2">
            <h2 id="week-days-heading" className="text-base font-semibold">
              Day by day
            </h2>
            <WeekStrip days={data.days} selectedDate={day?.date ?? null} onSelect={setSelectedDay} />
            {day ? (
              <p role="status" className="rounded-lg border border-border bg-surface px-3 py-2 text-sm">
                {day.logged ? (
                  <>
                    <span className="font-semibold">{dayShort(day.date)}</span>: {formatAu(day.session_rpe_load)}{" "}
                    estimated · {formatSessionCount(day.sessions)}
                  </>
                ) : (
                  <>
                    <span className="font-semibold">{dayShort(day.date)}</span>: nothing logged.{" "}
                    <Link href="/today" className="font-semibold text-primary underline-offset-2 hover:underline">
                      Log a session
                    </Link>
                  </>
                )}
              </p>
            ) : null}
          </section>

          <WeekSummary week={data} onExplain={setExplainStat} />

          <p className="text-xs text-muted">
            Knowledge base version {data.kb_version} · Engine version {data.engine_version}
          </p>

          <ExplainPanel
            open={explainStat !== null}
            content={explainStat ? explainWeekStat(data, explainStat) : null}
            onClose={() => setExplainStat(null)}
          />
        </>
      ) : null}
    </div>
  );
}
