"use client";

import { Input, Select } from "@/components/ui";
import { SURFACE_OPTIONS } from "@/lib/labels";
import {
  TOURNAMENT_END_LABEL,
  TOURNAMENT_LOCATION_LABEL,
  TOURNAMENT_NAME_LABEL,
  TOURNAMENT_START_LABEL,
  TOURNAMENT_SURFACE_LABEL,
} from "@/lib/tennis/copy";
import { TOURNAMENT_TEXT_MAX, type TournamentForm, type TournamentFormErrors } from "@/lib/tennis/tournamentForm";

const SURFACE_SELECT_OPTIONS = [{ value: "", label: "Not set" }, ...SURFACE_OPTIONS];

type TournamentFormFieldsProps = {
  idPrefix: string;
  form: TournamentForm;
  errors: TournamentFormErrors;
  onChange: (patch: Partial<TournamentForm>) => void;
  disabled?: boolean;
};

/** Name, first and last day, surface and location of a tournament. */
export function TournamentFormFields({ idPrefix, form, errors, onChange, disabled = false }: TournamentFormFieldsProps) {
  const id = (field: string) => `${idPrefix}-${field}`;
  return (
    <div className="flex flex-col gap-4">
      <Input
        id={id("name")}
        name="tournament_name"
        label={TOURNAMENT_NAME_LABEL}
        autoComplete="off"
        maxLength={TOURNAMENT_TEXT_MAX}
        value={form.name}
        disabled={disabled}
        onChange={(event) => onChange({ name: event.target.value })}
        error={errors.name}
      />
      <div className="grid grid-cols-2 gap-3">
        <Input
          id={id("start_date")}
          name="start_date"
          label={TOURNAMENT_START_LABEL}
          type="date"
          value={form.start_date}
          disabled={disabled}
          onChange={(event) => onChange({ start_date: event.target.value })}
          error={errors.start_date}
        />
        <Input
          id={id("end_date")}
          name="end_date"
          label={TOURNAMENT_END_LABEL}
          type="date"
          value={form.end_date}
          disabled={disabled}
          onChange={(event) => onChange({ end_date: event.target.value })}
          error={errors.end_date}
        />
      </div>
      <Select
        id={id("surface")}
        name="tournament_surface"
        label={TOURNAMENT_SURFACE_LABEL}
        optional
        options={SURFACE_SELECT_OPTIONS}
        value={form.surface}
        disabled={disabled}
        onChange={(event) => onChange({ surface: event.target.value as TournamentForm["surface"] })}
      />
      <Input
        id={id("location")}
        name="location"
        label={TOURNAMENT_LOCATION_LABEL}
        optional
        autoComplete="off"
        maxLength={TOURNAMENT_TEXT_MAX}
        value={form.location}
        disabled={disabled}
        onChange={(event) => onChange({ location: event.target.value })}
        error={errors.location}
      />
    </div>
  );
}
