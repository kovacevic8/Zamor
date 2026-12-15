import type { WeeklySummary } from "@/lib/api/types";
import {
  HARD_DAYS_HINT,
  HARD_DAYS_LABEL,
  HARD_SETS_LABEL,
  LIFTS_LABEL,
  REST_DAYS_HINT,
  REST_DAYS_LABEL,
  SESSION_TYPES_HEADING,
  SESSION_TYPE_LABELS,
  SETS_LABEL,
  STRENGTH_CAPTION,
  STRENGTH_HEADING,
  VOLUME_LOAD_LABEL,
  dayCounts,
  describeLift,
  describeLiftLastWeek,
  describeSessionType,
  formatKg,
  lastWeekText,
  sessionTypeBar,
  sessionTypeRows,
  strengthOf,
} from "@/lib/load/weekBreakdown";

type WeekBreakdownProps = {
  week: Pick<WeeklySummary, "by_session_type" | "hard_days" | "rest_days" | "strength">;
  /** Makes the heading ids unique when the block is on a page twice. */
  idPrefix?: string;
  className?: string;
};

const EYEBROW = "font-mono text-[11px] leading-[14px] font-normal tracking-[.08em] text-muted uppercase";

/**
 * The week in plain counts (docs/DESIGN.md 16.20), Detailed on Today and Trends: the load by
 * session type as bars with AU and minutes, hard days and rest days as two counts, and the
 * strength work per lift with last week beside it. Everything is the athlete's own log, in its
 * own unit; a bar is a length in the neutral ink, never the load scale, and nothing carries a
 * level or a target. Renders nothing in a shared view (the API sends none of it).
 */
export function WeekBreakdown({ week, idPrefix = "week", className }: WeekBreakdownProps) {
  const types = sessionTypeRows(week);
  const days = dayCounts(week);
  const strength = strengthOf(week);
  if (types.length === 0 && days === null && strength === null) return null;
  const typesId = `${idPrefix}-session-types`;
  const strengthId = `${idPrefix}-strength`;
  return (
    <div className={`flex flex-col gap-6 ${className ?? ""}`} data-testid="week-breakdown">
      {days ? (
        <dl className="grid grid-cols-2 gap-x-10 gap-y-2" data-testid="day-counts">
          <div className="flex flex-col gap-0.5" data-testid="hard-days">
            <dt className={EYEBROW}>{HARD_DAYS_LABEL}</dt>
            <dd className="text-[22px] leading-7 font-medium tabular-nums">{days.hard}</dd>
            <dd className="text-[13px] leading-[18px] text-muted">{HARD_DAYS_HINT}</dd>
          </div>
          <div className="flex flex-col gap-0.5" data-testid="rest-days">
            <dt className={EYEBROW}>{REST_DAYS_LABEL}</dt>
            <dd className="text-[22px] leading-7 font-medium tabular-nums">{days.rest}</dd>
            <dd className="text-[13px] leading-[18px] text-muted">{REST_DAYS_HINT}</dd>
          </div>
        </dl>
      ) : null}

      {types.length > 0 ? (
        <section aria-labelledby={typesId} className="flex flex-col gap-2" data-testid="session-types">
          <h2 id={typesId} className={EYEBROW}>
            {SESSION_TYPES_HEADING}
          </h2>
          <ul className="grid grid-cols-1 gap-x-10 gap-y-3 lg:grid-cols-2">
            {types.map((row) => (
              <li key={row.type} className="flex flex-col gap-1" data-session-type={row.type}>
                <span className="flex flex-wrap items-baseline justify-between gap-x-3">
                  <span className="text-[15px] leading-5 font-medium">{SESSION_TYPE_LABELS[row.type]}</span>
                  <span className="font-mono text-[13px] text-muted tabular-nums">{describeSessionType(row)}</span>
                </span>
                {/* A length against the week's largest type; the numbers beside it carry the value. */}
                <span className="app-structure-track" aria-hidden="true">
                  <span className="block h-full bg-[var(--color-muted)]" style={{ width: `${String(Math.round(sessionTypeBar(row, types) * 100))}%` }} />
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {strength ? (
        <section aria-labelledby={strengthId} className="flex flex-col gap-2" data-testid="strength-block">
          <h2 id={strengthId} className={EYEBROW}>
            {STRENGTH_HEADING}
          </h2>
          <dl className="grid grid-cols-3 gap-x-6 gap-y-1">
            <StrengthTotal label={VOLUME_LOAD_LABEL} value={formatKg(strength.volume_load_kg)} lastWeek={lastWeekText(strength.previous_week_volume_load_kg, (value) => formatKg(value))} testId="strength-volume" />
            <StrengthTotal label={SETS_LABEL} value={String(strength.sets)} lastWeek={lastWeekText(strength.previous_week_sets, String)} testId="strength-sets" />
            <StrengthTotal label={HARD_SETS_LABEL} value={String(strength.hard_sets)} lastWeek={lastWeekText(strength.previous_week_hard_sets, String)} testId="strength-hard-sets" />
          </dl>
          <ul className="grid grid-cols-1 gap-x-10 lg:grid-cols-2" aria-label={LIFTS_LABEL}>
            {strength.lifts.map((lift) => {
              const lastWeek = describeLiftLastWeek(lift);
              return (
                <li key={lift.canonical_id ?? lift.name} className="flex flex-col gap-0.5 border-b border-border py-2 text-sm" data-lift={lift.canonical_id ?? lift.name}>
                  <span className="text-[15px] leading-5 font-medium">{lift.name}</span>
                  <span className="tabular-nums">{lift.sets > 0 || lift.entries > 0 ? describeLift(lift) : "Not logged this week"}</span>
                  {lastWeek ? <span className="text-muted tabular-nums">{lastWeek}</span> : null}
                </li>
              );
            })}
          </ul>
          <p className="text-[13px] leading-[18px] text-muted">{STRENGTH_CAPTION}</p>
        </section>
      ) : null}
    </div>
  );
}

function StrengthTotal({ label, value, lastWeek, testId }: { label: string; value: string; lastWeek: string | null; testId: string }) {
  return (
    <div className="flex flex-col gap-0.5" data-testid={testId}>
      <dt className="text-[13px] leading-[18px] text-muted">{label}</dt>
      <dd className="text-[17px] leading-6 font-medium tabular-nums">{value}</dd>
      {lastWeek ? <dd className="text-[13px] leading-[18px] text-muted tabular-nums">{lastWeek}</dd> : null}
    </div>
  );
}
