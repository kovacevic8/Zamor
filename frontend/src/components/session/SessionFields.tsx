"use client";

import { useAthleteCapabilities } from "@/components/layout/AthleteProvider";
import { Input, Select, TextArea } from "@/components/ui";
import { SPORT_OPTIONS, SURFACE_OPTIONS } from "@/lib/labels";
import type { SessionForm, SessionFormErrors } from "@/lib/session/activityForm";
import { LIMITS } from "@/lib/session/activityForm";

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
};

/**
 * Session-level fields: sport, date, total duration, session RPE, surface, notes. Phase 7: the
 * court surface is a tennis field (`surface` capability); it is still shown when the session
 * already carries one, so a stored value is never hidden or dropped.
 */
export function SessionFields({ idPrefix, form, errors, onChange, fields = "all" }: SessionFieldsProps) {
  const id = (field: string) => `${idPrefix}-${field}`;
  const capabilities = useAthleteCapabilities();
  const showSurface = capabilities.surface || form.surface !== "";
  return (
    <div className="flex flex-col gap-4">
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
        <div className="grid grid-cols-2 gap-3">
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
      <div className="grid grid-cols-2 gap-3">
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
      </div>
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
