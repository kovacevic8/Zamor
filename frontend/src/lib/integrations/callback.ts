/**
 * The OAuth callback lands back on `/you/connections?connected=<provider>` or
 * `?error=<code>&provider=<provider>` (docs/API.md "Connections"). This turns that query into the
 * message to show; anything else is no message.
 */
import { DEFAULT_BACKFILL_DAYS, callbackError, connectedMessage, providerName } from "./copy";

export type CallbackNotice = { kind: "success" | "error"; text: string };

/** `backfillDays` is `GET /connections` `backfill_days` (30 until it is known). */
export function callbackNotice(search: string, backfillDays: number = DEFAULT_BACKFILL_DAYS): CallbackNotice | null {
  const params = new URLSearchParams(search);
  const connected = params.get("connected");
  const error = params.get("error");
  if (error) return { kind: "error", text: callbackError(error, providerName(params.get("provider"))) };
  if (connected === "whoop" || connected === "garmin") return { kind: "success", text: connectedMessage(connected, backfillDays) };
  return null;
}

/** Whether the query carries anything from the callback (then it is cleaned from the URL). */
export function hasCallbackQuery(search: string): boolean {
  const params = new URLSearchParams(search);
  return params.has("connected") || params.has("error") || params.has("provider");
}
