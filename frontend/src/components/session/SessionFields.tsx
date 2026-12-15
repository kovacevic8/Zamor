"use client";

import { useAthleteCapabilities } from "@/components/layout/AthleteProvider";
import { Input, Select, TextArea } from "@/components/ui";
import { SPORT_OPTIONS, SURFACE_OPTIONS } from "@/lib/labels";
import type { SessionForm, SessionFormErrors } from "@/lib/session/activityForm";
import { LIMITS } from "@/lib/session/activityForm";
import { START_TIME_LABEL } from "@/lib/session/context";
import { EFFORT_ANCHOR_LEGEND } from "@/lib/session/effort";

/**
 * Shown while the duration or the effort rating is empty (docs/research/app-data-audit.md B1):
 * the session is saved either way, but adds nothing to the load numbers until both are there.
 */
export const NOT_COUNTED_NOTE = "Add duration and effort (RPE) to count this session in your load.";

const SURFACE_SELECT_OPTIONS = [{ value: "", label: "Not set" }, ...SURFACE_OPTIONS];

type SessionFieldsProps = {
  idPrefix: string;
  form: SessionForm;
  errors: SessionFormErrors;
  onChange: (patch: Partial<SessionForm>) => void;
  /**
   * `"all"` (review: a draft, everything is editable) or `"patchable"` (session detail: only
   * the fields `PATCH /sessions/{id}` accepts, so sport and date are left out) or `"plan"` (a
   * planned session: the date is the plan's own field and notes are never kept with a plan).
   */
  fields?: "all" | "patchable" | "plan";
  /**
   * Whether the start time is offered (default: everywhere but a plan). Off where the save path
   * cannot carry it (accepting a planned session), so nothing typed is dropped silently.
   */
  startTime?: boolean;
};

/**
 * Session-level fields: sport, date, total duration, session RPE, start time (a time of day,
 * entered by hand; not on a plan), surface, notes. Phase 7: the
 * court surface is a tennis field (`surface` capability); it is still shown when the session
 * already carries one, so a stored value is never hidden or dropped.
 */
export function SessionFields({ idPrefix, form, errors, onChange, fields = "all", startTime = fields !== "plan" }: SessionFieldsProps) {
  const id = (field: string) => `${idPrefix}-${field}`;
  const capabilities = useAthleteCapabilities();
  const showSurface = capabilities.surface || form.surface !== "";
  return (
    <div className="flex flex-col gap-[22px] lg:gap-8">
      {fields === "plan" ? (
        <Select
          id={id("sport")}
          name="sport"
          label="Sport"
          options={SPORT_OPTIONS}
          value={form.sport}
          onChange={(event) => onChange({ sport: event.target.value as SessionForm["sport"] })}
        />
      ) : null}
      {fields === "all" ? (
        <div className="grid grid-cols-2 gap-x-4 gap-y-[22px] lg:gap-8">
          <Select
            id={id("sport")}
            name="sport"
            label="Sport"
            options={SPORT_OPTIONS}
            value={form.sport}
            onChange={(event) => onChange({ sport: event.target.value as SessionForm["sport"] })}
          />
          <Input
            id={id("session_date")}
            name="session_date"
            label="Date"
            type="date"
            value={form.session_date}
            onChange={(event) => onChange({ session_date: event.target.value })}
            error={errors.session_date}
          />
        </div>
      ) : null}
      <div className="grid grid-cols-2 gap-x-4 gap-y-[22px] lg:gap-8">
        <Input
          id={id("duration_min")}
          name="duration_min"
          label="Total duration (min)"
          type="number"
          inputMode="decimal"
          min={0}
          max={LIMITS.duration_min.max}
          step="any"
          optional
          value={form.duration_min}
          onChange={(event) => onChange({ duration_min: event.target.value })}
          error={errors.duration_min}
        />
        <Input
          id={id("session_rpe")}
          name="session_rpe"
          label="Session RPE (0-10)"
          hint={EFFORT_ANCHOR_LEGEND}
          type="number"
          inputMode="decimal"
          min={LIMITS.rpe.min}
          max={LIMITS.rpe.max}
          step={0.5}
          optional
          value={form.session_rpe}
          onChange={(event) => onChange({ session_rpe: event.target.value })}
          error={errors.session_rpe}
        />
        {fields !== "plan" && (form.duration_min.trim() === "" || form.session_rpe.trim() === "") ? (
          <p className="col-span-2 -mt-2 text-[13px] leading-[18px] text-muted lg:-mt-4" data-testid="not-counted-hint">
            {NOT_COUNTED_NOTE}
          </p>
        ) : null}
      </div>
      {startTime ? (
        <Input
          id={id("start_time")}
          name="start_time"
          label={START_TIME_LABEL}
          type="time"
          optional
          value={form.start_time}
          onChange={(event) => onChange({ start_time: event.target.value })}
          error={errors.start_time}
        />
      ) : null}
      {showSurface ? (
        <Select
          id={id("surface")}
          name="surface"
          label="Surface"
          optional
          options={SURFACE_SELECT_OPTIONS}
          value={form.surface}
          onChange={(event) => onChange({ surface: event.target.value as SessionForm["surface"] })}
        />
      ) : null}
      {fields === "plan" ? null : (
      <TextArea
        id={id("notes")}
        name="notes"
        label="Notes"
        optional
        rows={2}
        maxLength={LIMITS.notes}
        value={form.notes}
        onChange={(event) => onChange({ notes: event.target.value })}
        error={errors.notes}
      />
      )}
    </div>
  );
}
