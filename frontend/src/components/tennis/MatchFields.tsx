"use client";

import { Button, ChoiceGroup, Input, RatingGroup, Select } from "@/components/ui";
import type { MatchResult, RetiredBy, Surface } from "@/lib/api/types";
import { MATCH_FORMAT_OPTIONS, MATCH_RESULT_OPTIONS, RETIRED_BY_OPTIONS, SURFACE_OPTIONS } from "@/lib/labels";
import {
  CLEAR_RETIRED_BY_LABEL,
  DOUBLES_LABEL,
  GAMES_PLAYED_HINT,
  GAMES_PLAYED_LABEL,
  MATCH_FORMAT_LABEL,
  MATCH_SURFACE_LABEL,
  OPPONENT_LEVEL_HINT,
  OPPONENT_LEVEL_LABEL,
  RESULT_LABEL,
  RETIRED_BY_LABEL,
  SCORE_HINT,
  SCORE_LABEL,
  SELF_RATING_HINT,
  SELF_RATING_LABEL,
  NOT_SAID_LABEL,
  SINGLES_LABEL,
  SINGLES_OR_DOUBLES_LABEL,
} from "@/lib/tennis/copy";
import {
  GAMES_PLAYED_MAX,
  OPPONENT_LEVEL_MAX_LENGTH,
  SCORE_MAX_LENGTH,
  retiredByApplies,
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

const FORMAT_SELECT_OPTIONS = [{ value: "", label: NOT_SAID_LABEL }, ...MATCH_FORMAT_OPTIONS];

type SinglesOrDoubles = "singles" | "doubles" | "unset";
const SINGLES_OR_DOUBLES_OPTIONS: ReadonlyArray<{ value: SinglesOrDoubles; label: string }> = [
  { value: "singles", label: SINGLES_LABEL },
  { value: "doubles", label: DOUBLES_LABEL },
  { value: "unset", label: NOT_SAID_LABEL },
];

/**
 * One match: score (optional, with the API's format hint), result chips, "who retired" chips
 * (only for a retirement: result Retired or a score ending in "ret"), opponent level, the
 * athlete's own 1-10 rating and the surface (default: the session's), then the detail entered
 * by hand: format, games played (a whole number) and singles or doubles. Every field is
 * labelled; errors are tied to their field.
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
        optional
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
      {retiredByApplies(form) ? (
        <div className="flex flex-col gap-1">
          <ChoiceGroup<RetiredBy>
            idPrefix={id("retired_by")}
            label={`${RETIRED_BY_LABEL} (optional)`}
            options={RETIRED_BY_OPTIONS}
            value={form.retired_by}
            disabled={disabled}
            onChange={(retired_by) => onChange({ retired_by })}
          />
          {form.retired_by !== null ? (
            <Button
              variant="ghost"
              className="self-start px-2 text-sm"
              disabled={disabled}
              onClick={() => onChange({ retired_by: null })}
            >
              {CLEAR_RETIRED_BY_LABEL}
            </Button>
          ) : null}
        </div>
      ) : null}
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
      <Select
        id={id("format")}
        name="match_format"
        label={MATCH_FORMAT_LABEL}
        optional
        options={FORMAT_SELECT_OPTIONS}
        value={form.format}
        disabled={disabled}
        onChange={(event) => onChange({ format: event.target.value as MatchForm["format"] })}
      />
      <Input
        id={id("games_played")}
        name="games_played"
        label={GAMES_PLAYED_LABEL}
        hint={GAMES_PLAYED_HINT}
        type="number"
        inputMode="numeric"
        min={0}
        max={GAMES_PLAYED_MAX}
        step={1}
        optional
        value={form.games_played}
        disabled={disabled}
        onChange={(event) => onChange({ games_played: event.target.value })}
        error={errors.games_played}
      />
      <ChoiceGroup<SinglesOrDoubles>
        idPrefix={id("doubles")}
        label={`${SINGLES_OR_DOUBLES_LABEL} (optional)`}
        options={SINGLES_OR_DOUBLES_OPTIONS}
        value={form.doubles === null ? "unset" : form.doubles ? "doubles" : "singles"}
        disabled={disabled}
        onChange={(next) => onChange({ doubles: next === "unset" ? null : next === "doubles" })}
      />
    </div>
  );
}
