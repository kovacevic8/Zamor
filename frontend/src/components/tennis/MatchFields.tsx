"use client";

import { Button, ChoiceGroup, Input, RatingGroup, Select } from "@/components/ui";
import type { MatchResult, Surface } from "@/lib/api/types";
import { MATCH_RESULT_OPTIONS, SURFACE_OPTIONS } from "@/lib/labels";
import {
  MATCH_SURFACE_LABEL,
  OPPONENT_LEVEL_HINT,
  OPPONENT_LEVEL_LABEL,
  RESULT_LABEL,
  SCORE_HINT,
  SCORE_LABEL,
  SELF_RATING_HINT,
  SELF_RATING_LABEL,
} from "@/lib/tennis/copy";
import {
  OPPONENT_LEVEL_MAX_LENGTH,
  SCORE_MAX_LENGTH,
  sessionSurfaceOptionLabel,
  type MatchForm,
  type MatchFormErrors,
} from "@/lib/tennis/matchForm";

type MatchFieldsProps = {
  idPrefix: string;
  form: MatchForm;
  errors: MatchFormErrors;
  onChange: (patch: Partial<MatchForm>) => void;
  /** The session's surface, the default for the match ("Same as the session (Clay)"). */
  sessionSurface: Surface | null;
  disabled?: boolean;
};

/**
 * One match: score (with the API's format hint), result chips, opponent level, the athlete's
 * own 1-10 rating and the surface (default: the session's). Every field is labelled; errors are
 * tied to their field.
 */
export function MatchFields({ idPrefix, form, errors, onChange, sessionSurface, disabled = false }: MatchFieldsProps) {
  const id = (field: string) => `${idPrefix}-${field}`;
  const surfaceOptions = [{ value: "", label: sessionSurfaceOptionLabel(sessionSurface) }, ...SURFACE_OPTIONS];
  return (
    <div className="flex flex-col gap-4">
      <Input
        id={id("score")}
        name="score"
        label={SCORE_LABEL}
        hint={SCORE_HINT}
        autoComplete="off"
        autoCapitalize="none"
        spellCheck={false}
        maxLength={SCORE_MAX_LENGTH * 2}
        placeholder="6-4 7-6(5)"
        value={form.score}
        disabled={disabled}
        onChange={(event) => onChange({ score: event.target.value })}
        error={errors.score}
      />
      <div className="flex flex-col gap-1">
        <ChoiceGroup<MatchResult>
          idPrefix={id("result")}
          label={RESULT_LABEL}
          options={MATCH_RESULT_OPTIONS}
          value={form.result === "" ? null : form.result}
          disabled={disabled}
          onChange={(result) => onChange({ result })}
        />
        {errors.result ? (
          <p id={id("result-error")} className="text-sm text-error" data-invalid-group="true">
            {errors.result}
          </p>
        ) : null}
      </div>
      <Input
        id={id("opponent_level")}
        name="opponent_level"
        label={OPPONENT_LEVEL_LABEL}
        hint={OPPONENT_LEVEL_HINT}
        optional
        autoComplete="off"
        maxLength={OPPONENT_LEVEL_MAX_LENGTH}
        value={form.opponent_level}
        disabled={disabled}
        onChange={(event) => onChange({ opponent_level: event.target.value })}
        error={errors.opponent_level}
      />
      <div className="flex flex-col gap-1">
        <RatingGroup
          idPrefix={id("self_rating")}
          label={`${SELF_RATING_LABEL} (optional)`}
          hint={SELF_RATING_HINT}
          min={1}
          max={10}
          value={form.self_rating}
          disabled={disabled}
          onChange={(self_rating) => onChange({ self_rating })}
        />
        {form.self_rating !== null ? (
          <Button
            variant="ghost"
            className="self-start px-2 text-sm"
            disabled={disabled}
            onClick={() => onChange({ self_rating: null })}
          >
            Clear rating
          </Button>
        ) : null}
      </div>
      <Select
        id={id("surface")}
        name="match_surface"
        label={MATCH_SURFACE_LABEL}
        optional
        options={surfaceOptions}
        value={form.surface}
        disabled={disabled}
        onChange={(event) => onChange({ surface: event.target.value as MatchForm["surface"] })}
      />
    </div>
  );
}
