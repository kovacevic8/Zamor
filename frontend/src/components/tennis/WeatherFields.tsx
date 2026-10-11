"use client";

import { ChoiceGroup } from "@/components/ui";
import type { HumidityBand, TemperatureBand } from "@/lib/api/types";
import { HUMIDITY_BAND_OPTIONS, TEMPERATURE_BAND_OPTIONS } from "@/lib/labels";
import {
  HUMIDITY_LABEL,
  INDOOR_LABEL,
  INDOOR_OPTION_LABEL,
  NOT_SAID_LABEL,
  OUTDOOR_OPTION_LABEL,
  TEMPERATURE_LABEL,
} from "@/lib/tennis/copy";
import type { Weather } from "@/lib/tennis/weather";

/** The radio value for "nothing said" (null in the API). */
const UNSET = "unset";
type Unset = typeof UNSET;

const TEMPERATURE_OPTIONS: ReadonlyArray<{ value: TemperatureBand | Unset; label: string }> = [
  ...TEMPERATURE_BAND_OPTIONS,
  { value: UNSET, label: NOT_SAID_LABEL },
];
const HUMIDITY_OPTIONS: ReadonlyArray<{ value: HumidityBand | Unset; label: string }> = [
  ...HUMIDITY_BAND_OPTIONS,
  { value: UNSET, label: NOT_SAID_LABEL },
];
const INDOOR_OPTIONS: ReadonlyArray<{ value: "indoor" | "outdoor" | Unset; label: string }> = [
  { value: "indoor", label: INDOOR_OPTION_LABEL },
  { value: "outdoor", label: OUTDOOR_OPTION_LABEL },
  { value: UNSET, label: NOT_SAID_LABEL },
];

type WeatherFieldsProps = {
  idPrefix: string;
  value: Weather;
  onChange: (next: Weather) => void;
  disabled?: boolean;
};

/**
 * Temperature band, humidity band and indoor/outdoor as tappable chips (radio groups with a
 * "Not said" option, so each answer can be taken back). Context only, never a load modifier.
 */
export function WeatherFields({ idPrefix, value, onChange, disabled = false }: WeatherFieldsProps) {
  const indoorValue = value.indoor === null ? UNSET : value.indoor ? "indoor" : "outdoor";
  return (
    <div className="flex flex-col gap-3">
      <ChoiceGroup
        idPrefix={`${idPrefix}-temperature`}
        label={TEMPERATURE_LABEL}
        options={TEMPERATURE_OPTIONS}
        value={value.temperature_band ?? UNSET}
        disabled={disabled}
        onChange={(next) => onChange({ ...value, temperature_band: next === UNSET ? null : next })}
      />
      <ChoiceGroup
        idPrefix={`${idPrefix}-humidity`}
        label={HUMIDITY_LABEL}
        options={HUMIDITY_OPTIONS}
        value={value.humidity_band ?? UNSET}
        disabled={disabled}
        onChange={(next) => onChange({ ...value, humidity_band: next === UNSET ? null : next })}
      />
      <ChoiceGroup
        idPrefix={`${idPrefix}-indoor`}
        label={INDOOR_LABEL}
        options={INDOOR_OPTIONS}
        value={indoorValue}
        disabled={disabled}
        onChange={(next) => onChange({ ...value, indoor: next === UNSET ? null : next === "indoor" })}
      />
    </div>
  );
}

/** The saved conditions as read-only chips ("Hot", "High humidity", "Outdoor"). */
export function WeatherChipList({ chips, label }: { chips: string[]; label: string }) {
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label={label}>
      {chips.map((chip) => (
        <li key={chip} className="inline-flex min-h-8 items-center rounded-chip bg-primary-soft px-3 text-sm font-medium">
          {chip}
        </li>
      ))}
    </ul>
  );
}
