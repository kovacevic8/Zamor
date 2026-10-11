/**
 * The athlete's weather context for a session (docs/API.md "Session extras and weather
 * context"): temperature band, humidity band, indoor. Context only: never a load modifier
 * (Phase 4 decision 3), so nothing here touches an estimate.
 */
import type { HumidityBand, SessionDetail, SessionExtras, SessionPatch, TemperatureBand } from "@/lib/api/types";
import { HUMIDITY_BAND_LABELS, TEMPERATURE_BAND_LABELS } from "@/lib/labels";
import { INDOOR_OPTION_LABEL, OUTDOOR_OPTION_LABEL } from "./copy";

export type Weather = {
  temperature_band: TemperatureBand | null;
  humidity_band: HumidityBand | null;
  indoor: boolean | null;
};

export const EMPTY_WEATHER: Weather = { temperature_band: null, humidity_band: null, indoor: null };

export function weatherOf(source: Pick<SessionDetail, "temperature_band" | "humidity_band" | "indoor"> | SessionExtras | null | undefined): Weather {
  if (!source) return EMPTY_WEATHER;
  return {
    temperature_band: source.temperature_band ?? null,
    humidity_band: source.humidity_band ?? null,
    indoor: source.indoor ?? null,
  };
}

/** The chips of a saved session, in a fixed order: "Hot", "High humidity", "Outdoor". Empty when nothing was said. */
export function weatherChips(weather: Weather): string[] {
  const chips: string[] = [];
  if (weather.temperature_band) chips.push(TEMPERATURE_BAND_LABELS[weather.temperature_band]);
  if (weather.humidity_band) chips.push(HUMIDITY_BAND_LABELS[weather.humidity_band]);
  if (weather.indoor !== null) chips.push(weather.indoor ? INDOOR_OPTION_LABEL : OUTDOOR_OPTION_LABEL);
  return chips;
}

/** The `SessionPatch` for the weather fields that changed (explicit null clears); empty when nothing changed. */
export function weatherDiff(before: Weather, after: Weather): SessionPatch {
  const patch: SessionPatch = {};
  if (before.temperature_band !== after.temperature_band) patch.temperature_band = after.temperature_band;
  if (before.humidity_band !== after.humidity_band) patch.humidity_band = after.humidity_band;
  if (before.indoor !== after.indoor) patch.indoor = after.indoor;
  return patch;
}

/**
 * The confirmed extras for `POST /sessions`: null when there is nothing to send, so a session
 * without matches or weather saves exactly as before Phase 4.
 */
export function buildExtras(matches: SessionExtras["matches"], weather: Weather): SessionExtras | null {
  const list = matches ?? [];
  if (list.length === 0 && weather.temperature_band === null && weather.humidity_band === null && weather.indoor === null) {
    return null;
  }
  return { matches: list, ...weather };
}
