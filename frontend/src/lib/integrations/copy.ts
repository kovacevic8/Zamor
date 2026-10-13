/**
 * Every string of the Phase 6 "Connect data" (`/you/connections`) and "Review workouts"
 * (`/you/connections/workouts`) screens and the Today row, in one place for the safety review
 * and the banned-wording scan (docs/SAFETY_AND_LANGUAGE.md). Plain words a 13-year-old can
 * read. Imported workouts never count until the athlete confirms them (docs/API.md
 * "Reconciliation"); energy (calories) is never shown.
 */
import type { ConnectionErrorCode, ConnectionStatus, ImportCounts, Provider } from "@/lib/api/types";
import { waitText } from "@/lib/account/copy";

// --- /you entry --------------------------------------------------------------------------------

export const CONNECTIONS_HEADING = "Connected data";
export const CONNECTIONS_LINK = "Connect WHOOP or Garmin, or import from Apple Health";

// --- /you/connections --------------------------------------------------------------------------

export const CONNECT_TITLE = "Connect data";
export const BACK_TO_YOU = "Back to You";
export const CONNECT_INTRO =
  "Bring in workouts, heart rate and sleep from your phone or watch. Imported workouts don't count until you confirm them.";

export const APPLE_HEADING = "Apple Health";
export const HOW_TO_HEADING = "How to get the file";
/** docs/API.md "Imports": the zip from Health > profile > Export All Health Data, or its export.xml. */
export const HOW_TO_STEPS: readonly string[] = [
  "On your iPhone, open the Health app.",
  "Tap your profile picture, then Export All Health Data.",
  "Share the zip file to this device (for example with AirDrop or Files).",
  "Choose it below. You can pick the zip, or the export.xml inside it.",
];

/** The two privacy lines, verbatim (Phase 6 plan, default 1). */
export const PRIVACY_LINES: readonly string[] = [
  "We keep workouts, resting heart rate, heart rate variability and sleep time from the last 180 days.",
  "The file itself is deleted right after reading.",
];

export const FILE_LABEL = "Apple Health export (.zip or .xml)";
export const FILE_HINT = "Large exports can take a minute to upload.";
export const NO_FILE_CHOSEN = "Choose a file first.";
export const IMPORT_BUTTON = "Import";
export const READING_STATUS = "Reading your file…";
export const CANCEL_UPLOAD = "Cancel";
export const UPLOAD_CANCELLED = "Upload cancelled. Nothing was imported.";
/** Shown while the background import runs (launch final L4): the job id lives only in this page. */
export const READING_LEAVE_NOTE = "You can leave this page; new workouts will appear in Review workouts.";
/** After about 15 minutes of polling without an answer. */
export const STILL_WORKING = "Still working — check back later.";
/** Polling stopped on an unexpected answer; the import itself may still finish. */
export const JOB_CHECK_ERROR = "Couldn't check on your import. If it finishes, new workouts will appear in Review workouts.";

export function uploadingStatus(percent: number | null): string {
  return percent === null ? "Uploading…" : `Uploading… ${String(percent)}%`;
}

/** Accepted by the picker and checked before uploading; the server decides by content too. */
export const ACCEPTED_EXTENSIONS: readonly string[] = [".zip", ".xml"];
export const ACCEPT_ATTRIBUTE = ".zip,.xml,application/zip,application/xml,text/xml";

export const WRONG_FILE =
  "That doesn't look like an Apple Health export. Choose the .zip file from the Health app, or the export.xml inside it.";
export const INVALID_FILE =
  "We couldn't read that file as an Apple Health export. Nothing was imported. Export it again from the Health app and upload the zip or export.xml.";
export const TOO_LARGE = "That file is too large to import. Nothing was imported.";
export const IMPORT_ERROR = "Couldn't import that file. Nothing was imported. Please try again.";

export function importRateLimited(retryAfter: number | undefined): string {
  const when = retryAfter === undefined ? "Please try again later." : `You can try again in ${waitText(retryAfter)}.`;
  return `You've imported several files in the last hour. ${when}`;
}

export const RESULT_HEADING = "Import finished";

function plural(n: number, one: string, many: string): string {
  return `${String(n)} ${n === 1 ? one : many}`;
}

/** `ImportCounts` in plain words, one line each, skipping zero lines (never an empty list). */
export function importResultLines(counts: {
  workouts_new: number;
  workouts_existing: number;
  recovery_days: number;
  recovery_existing: number;
  skipped: number;
}): string[] {
  const lines: string[] = [];
  lines.push(counts.workouts_new === 0 ? "No new workouts." : `${plural(counts.workouts_new, "new workout", "new workouts")} to review.`);
  if (counts.workouts_existing > 0) {
    lines.push(`${plural(counts.workouts_existing, "workout was", "workouts were")} already here.`);
  }
  lines.push(
    counts.recovery_days === 0
      ? "No new heart rate or sleep values."
      : `${plural(counts.recovery_days, "new heart rate or sleep value", "new heart rate and sleep values")} (one measure on one day each).`,
  );
  if (counts.recovery_existing > 0) {
    lines.push(`${plural(counts.recovery_existing, "value was", "values were")} already here and stayed the same.`);
  }
  if (counts.skipped > 0) {
    lines.push(`${plural(counts.skipped, "item was", "items were")} skipped: older than 180 days, in the future, or not readable.`);
  }
  return lines;
}

export function reviewWorkoutsLink(count: number): string {
  return count === 1 ? "Review 1 workout" : `Review ${String(count)} workouts`;
}
export const REVIEW_WORKOUTS_LINK = "Review imported workouts";

export const HEALTH_CONNECT_HEADING = "Google Health Connect";
export const HEALTH_CONNECT_NOTE = "Google Health Connect needs our phone app, which isn't available yet.";

export const REMOVE_HEADING = "Remove imported values";
export const REMOVE_TEXT =
  "Deletes the resting heart rate, heart rate variability and sleep values imported from Apple Health. Your logged sessions stay. To remove an imported workout, open Review workouts.";
export const REMOVE_BUTTON = "Delete Apple Health heart rate and sleep values";
export const REMOVE_CONFIRM_HEADING = "Delete these values?";
export const REMOVE_CONFIRM_TEXT = "They can't be brought back, but you can import the file again.";
export const REMOVE_CONFIRM = "Yes, delete them";
export const REMOVE_CANCEL = "Cancel";
export const REMOVE_DONE = "Deleted your Apple Health heart rate and sleep values.";
export const REMOVE_ERROR = "Couldn't delete those values. Please try again.";

// --- /you/connections/workouts ----------------------------------------------------------------

export const REVIEW_TITLE = "Review workouts";
export const BACK_TO_CONNECT = "Back to Connect data";
/** Verbatim (AC6.2): nothing counts until the athlete confirms. */
export const NOT_COUNTED_LINE = "Imported workouts don't count until you confirm them.";
export const REVIEW_INTRO =
  "Link a workout to a session you already logged, add it as a new session, or ignore it.";

export const STATUS_TABS_LABEL = "Workouts";
export const STATUS_TAB_LABELS = {
  unreviewed: "To review",
  linked: "Linked",
  added: "Added",
  ignored: "Ignored",
} as const;

export const EMPTY_TITLES = {
  unreviewed: "Nothing to review",
  linked: "No linked workouts",
  added: "No workouts added as sessions",
  ignored: "No ignored workouts",
} as const;
export const EMPTY_UNREVIEWED_DESCRIPTION = "Connect an app or import a file from Apple Health to see your workouts here.";
export const IMPORT_LINK = "Connect data";

export const FROM_APPLE_HEALTH = "From Apple Health";
export const FROM_HEALTH_CONNECT = "From Health Connect";
export const FROM_WHOOP = "From WHOOP";
export const FROM_GARMIN = "From Garmin";

export const SUGGESTION_NONE = "No logged session on this day matches it.";
export function suggestionHeading(weekday: string, sportLabel: string): string {
  return `Looks like your ${weekday} ${sportLabel.toLowerCase()} session`;
}

export const LINK_ACTION = "Link to this session";
export const ADD_ACTION = "Add as session";
export const IGNORE_ACTION = "Ignore";
export const UNLINK_ACTION = "Unlink";
export const RESTORE_ACTION = "Move back to review";
export const DELETE_ACTION = "Delete";
export const CANCEL_ACTION = "Cancel";

export const LINK_HEADING = "Link this workout";
export const LINK_EXPLAIN = "Linking marks them as the same session, so nothing is counted twice. Your session's load stays as it is.";
export function watchDurationLabel(watchMin: string, yoursMin: string): string {
  return `Use the watch's duration (${watchMin}) instead of yours (${yoursMin})`;
}
export function watchDurationNoSessionLabel(watchMin: string): string {
  return `Use the watch's duration (${watchMin}) for the session (it has none yet)`;
}
export const WATCH_DURATION_HINT = "This changes the session's duration, so its estimated load is worked out again.";
export const CONFIRM_LINK = "Confirm link";

// Manual link: pick a logged session from the workout's day or the day either side.
export const PICK_OTHER_ACTION = "Link to a different session";
export const PICK_ACTION = "Link to a logged session";
export const PICK_HEADING = "Choose a session to link";
export function pickIntro(dayText: string): string {
  return `Your logged sessions from the day before to the day after ${dayText}. Sessions already linked to a workout aren't shown.`;
}
export function pickEmpty(dayText: string): string {
  return `No other logged sessions around ${dayText}. You can add the workout as a session instead.`;
}
export const PICK_REQUIRED = "Choose a session first.";
export const CANDIDATES_LOADING = "Fetching your logged sessions";
export const CANDIDATES_FETCH_ERROR = "Couldn't fetch your logged sessions. Please try again.";
/** "Tennis · 80 min · RPE 6" (parts the session doesn't have are left out). */
export function candidateDetails(sportText: string, durationText: string | null, rpe: number | null): string {
  return [sportText, durationText, rpe === null ? null : `RPE ${String(rpe)}`].filter((part): part is string => part !== null).join(" · ");
}

export const ADD_HEADING = "Add as a new session";
export function addExplain(durationText: string): string {
  return `${NOT_COUNTED_LINE} Adding it logs a session with the watch's duration (${durationText}) and the effort you pick.`;
}
export const RPE_LABEL = "Session RPE (0-10)";
export const RPE_HINT = "0 = rest · 10 = maximal";
export const RPE_REQUIRED = "Pick how hard it was, from 0 to 10.";
export const CONFIRM_ADD = "Add session";

export const DELETE_CONFIRM_TEXT = "Delete this imported workout? Your logged sessions stay.";
export const CONFIRM_DELETE = "Yes, delete";

export const LINKED_TO = "Linked to your session";
export const ADDED_AS = "Added as a session";
export const OPEN_SESSION = "Open the session";
export const USES_WATCH_DURATION = "The session uses the watch's duration.";
export const SESSION_GONE = "The session it belonged to was deleted.";
/** `WorkoutOut.source_deleted_at` on a linked or added workout (docs/INTEGRATIONS.md section 5). */
export function sourceDeletedNote(sourceName: string): string {
  return `${sourceName} no longer has this workout. Your session is unchanged.`;
}
export const ADDED_CANNOT_UNDO = "To undo, delete the session itself.";
export const IGNORED_NOTE = "Ignored. It doesn't count toward anything.";

export const DONE_LINKED = "Linked. Nothing is counted twice.";
export const DONE_ADDED = "Added. It counts toward your estimated load now.";
export const DONE_IGNORED = "Ignored.";
export const DONE_UNLINKED = "Unlinked. It's back in To review.";
export const DONE_RESTORED = "Moved back to To review.";
export const DONE_DELETED = "Deleted.";

export const ACTION_ERROR = "Couldn't do that. Please try again.";
export const WORKOUTS_FETCH_ERROR = "Couldn't fetch your imported workouts. Please try again.";
export const SHOW_MORE = "Show more";

export function heartRateLine(avg: number | null, max: number | null): string | null {
  if (avg === null && max === null) return null;
  const parts: string[] = [];
  if (avg !== null) parts.push(`average ${String(Math.round(avg))} bpm`);
  if (max !== null) parts.push(`highest ${String(Math.round(max))} bpm`);
  const text = parts.join(", ");
  return `Heart rate: ${text}`;
}

export function distanceLine(metres: number | null): string | null {
  if (metres === null || metres <= 0) return null;
  return metres >= 1000 ? `Distance: ${(Math.round(metres / 100) / 10).toString()} km` : `Distance: ${String(Math.round(metres))} m`;
}

// --- Today row ----------------------------------------------------------------------------------

export function workoutsToReviewLabel(count: number): string {
  return count === 1 ? "1 workout to review" : `${String(count)} workouts to review`;
}
export const WORKOUTS_TO_REVIEW_HINT = "From your apps and imports. They don't count until you confirm them.";

// --- Connected apps (integrations, docs/INTEGRATIONS.md, docs/API.md "Connections") -----------
// Plain provider names, no logos. What Zamor keeps is listed exactly (plan default 1); readiness
// scores the providers send are discarded, never stored or shown.

export const PROVIDER_NAMES: Record<Provider, string> = {
  whoop: "WHOOP",
  garmin: "Garmin",
};

/** Name for a provider from the URL (`?provider=`); anything unknown is "the app". */
export function providerName(value: string | null | undefined): string {
  return value === "whoop" || value === "garmin" ? PROVIDER_NAMES[value] : "the app";
}

export const CONNECTED_APPS_HEADING = "Connected apps";
export const CONNECTED_APPS_INTRO = "Connect an account once and new workouts, heart rate and sleep come in on their own.";

/**
 * What Zamor keeps from each provider, verbatim. The providers also send their own readiness-style
 * scores; Zamor receives and discards them (never stored or shown), and says so plainly.
 */
export const PROVIDER_READS: Record<Provider, string> = {
  whoop:
    "Zamor keeps your workouts, resting heart rate, heart rate variability and sleep time. WHOOP also sends its Recovery and Strain scores; Zamor doesn't keep or show them.",
  garmin:
    "Zamor keeps your workouts, resting heart rate, heart rate variability and sleep time. Garmin also sends Body Battery, stress and readiness; Zamor doesn't keep or show them.",
};

export const STATUS_LABELS: Record<ConnectionStatus, string> = {
  not_connected: "Not connected",
  active: "Connected",
  error: "Reconnect needed",
  revoked: "Access ended",
};
export const NOT_AVAILABLE = "Not available yet";
export const NOT_AVAILABLE_TEXT = "This connection isn't available yet. You can still import from Apple Health below.";

export function connectedOn(dateText: string): string {
  return `Connected on ${dateText}`;
}
export function lastUpdated(dateTimeText: string): string {
  return `Last updated ${dateTimeText}`;
}
export const NOT_UPDATED_YET = "Not updated yet";

/** Garmin ended access (a deregistration notification: status `revoked`, docs/INTEGRATIONS.md 12.5). */
export const GARMIN_ACCESS_ENDED = "Garmin access ended. Connect again to keep getting data.";
/**
 * The athlete withdrew a permission Zamor needs (Garmin only: status `error`, `last_error_code`
 * `permissions_missing`, docs/INTEGRATIONS.md section 12.1 item 4). Repeated sign-in failures
 * (`reauthorize`) use the general reconnect line instead.
 */
export const PERMISSIONS_MISSING = "Zamor needs permission to read activities and health data. Allow both in Garmin Connect, or connect again.";

/**
 * The connection's own state in plain words (status `error` / `revoked`, `last_error_code`).
 * `provider` picks the provider-specific line (Garmin's deregistration).
 */
export function connectionProblem(name: string, status: ConnectionStatus, code: ConnectionErrorCode | null, provider?: Provider): string | null {
  if (code === "permissions_missing") return PERMISSIONS_MISSING;
  if (provider === "garmin" && status === "revoked") return GARMIN_ACCESS_ENDED;
  if (status === "error" || code === "reauthorize" || code === "token_unreadable") {
    return `${name} needs you to connect again before new data can come in.`;
  }
  if (status === "revoked") return `${name} ended Zamor's access. Connect again to keep your data coming in.`;
  if (code === "provider_unavailable") return `${name} couldn't be reached last time. Zamor will try again, or tap Sync now.`;
  if (code === "auth_failed") return `${name} didn't accept the last update. Zamor will try again.`;
  if (code === "invalid_response") return `Some data from ${name} couldn't be read last time. Zamor will try again.`;
  return null;
}

export const CONNECT_ACTION = "Connect";
export const RECONNECT_ACTION = "Connect again";
export const SYNC_ACTION = "Sync now";
export const DISCONNECT_ACTION = "Disconnect";

// Consent step before leaving for the provider.
export function consentHeading(name: string): string {
  return `Before you connect ${name}`;
}
export const CONSENT_NOT_COUNTED = "Workouts don't count toward your load until you confirm them.";
/** Days of history added on connect when the API doesn't say (`GET /connections` `backfill_days`). */
export const DEFAULT_BACKFILL_DAYS = 30;
function daysText(days: number): string {
  return days === 1 ? "day" : `${String(days)} days`;
}
export function consentLastDays(days: number = DEFAULT_BACKFILL_DAYS): string {
  return `Zamor adds your last ${daysText(days)}, then keeps up to date. You can disconnect any time.`;
}
export const CONSENT_MINOR_LINE = "If you're under 18, check with a parent or guardian first.";
export function continueTo(name: string): string {
  return `Continue to ${name}`;
}
export const CONSENT_CANCEL = "Cancel";
export function redirectingTo(name: string): string {
  return `Opening ${name}…`;
}

export function startError(name: string, status: number, code: string, retryAfter: number | undefined): string {
  if (code === "provider_disabled") return `${name} isn't available yet.`;
  if (status === 429 || code === "rate_limited") {
    const when = retryAfter === undefined ? "Please try again later." : `You can try again in ${waitText(retryAfter)}.`;
    return `You've started connecting several times in the last hour. ${when}`;
  }
  return `Couldn't start connecting ${name}. Please try again.`;
}

// Coming back from the provider (`?connected=` / `?error=&provider=`).
export function connectedMessage(provider: Provider, days: number = DEFAULT_BACKFILL_DAYS): string {
  return provider === "garmin"
    ? `Garmin is connected. Garmin will send your last ${daysText(days)} shortly.`
    : `WHOOP is connected. Your last ${daysText(days)} ${days === 1 ? "is" : "are"} being added.`;
}

export function callbackError(code: string, name: string): string {
  switch (code) {
    case "access_denied":
      return `${name} wasn't connected because access wasn't allowed. You can try again any time.`;
    case "invalid_state":
      return `That connection attempt expired or was already used. Nothing was connected. Please try again.`;
    case "not_signed_in":
      return `You were signed out while connecting, so ${name} wasn't connected. Please try again.`;
    case "provider_disabled":
      return `${name} isn't available yet.`;
    case "exchange_failed":
      return `${name} didn't confirm the connection. Nothing was connected. Please try again.`;
    case "provider_unavailable":
      return `${name} isn't answering right now. Nothing was connected. Please try again later.`;
    case "account_in_use":
      return `This ${name} account is already connected to another Zamor account. Disconnect it there first.`;
    default:
      return `Couldn't connect ${name}. Please try again.`;
  }
}
export const DISMISS = "Dismiss";

// Sync now.
export function syncingStatus(name: string): string {
  return `Fetching new data from ${name}…`;
}
/** Garmin's Sync now only asks Garmin to re-send data (counts are always zero, docs/API.md "Connections"). */
export const GARMIN_SYNC_REQUESTED = "Garmin will send your data shortly. Check back in a few minutes.";
export function syncDone(name: string, counts: Pick<ImportCounts, "workouts_new" | "recovery_days">, provider?: Provider, complete: boolean = true): string {
  if (provider === "garmin") return GARMIN_SYNC_REQUESTED;
  const workouts = counts.workouts_new === 0 ? "no new workouts" : `${plural(counts.workouts_new, "new workout", "new workouts")} to review`;
  const values =
    counts.recovery_days === 0 ? "no new heart rate or sleep values" : plural(counts.recovery_days, "new heart rate or sleep value", "new heart rate and sleep values");
  if (!complete) return `Fetched part of your ${name} data: ${workouts}, ${values}. The rest comes in with the next update.`;
  return `${name} is up to date: ${workouts}, ${values}.`;
}
export function syncError(name: string, status: number, code: string, retryAfter: number | undefined): string {
  if (code === "reconnect_required") return `${name} needs you to connect again before new data can come in.`;
  if (code === "not_connected") return `${name} isn't connected.`;
  if (code === "provider_disabled") return `${name} isn't available yet.`;
  if (status === 429 || code === "rate_limited") {
    const when = retryAfter === undefined ? "Please try again later." : `You can try again in ${waitText(retryAfter)}.`;
    return `You've synced several times in the last hour. ${when}`;
  }
  if (status === 503 || code === "provider_unavailable") return `${name} isn't answering right now. Please try again later.`;
  return `Couldn't sync ${name}. Please try again.`;
}

// Disconnect.
export function disconnectHeading(name: string): string {
  return `Disconnect ${name}?`;
}
export function disconnectText(name: string): string {
  return `Zamor stops getting data from ${name} and gives up its access.`;
}
export const DISCONNECT_CHOICE_LEGEND = "What about the data already added?";
export const KEEP_DATA_OPTION = "Keep the data already added";
export function deleteDataOption(name: string): string {
  return `Also delete ${name} heart rate and sleep values, and workouts you haven't linked or added`;
}
export const DELETE_DATA_HINT = "Workouts you linked or added as sessions stay, and so do your sessions.";
export const CONFIRM_DISCONNECT = "Disconnect";
export function disconnected(name: string, deletedData: boolean): string {
  return deletedData
    ? `${name} is disconnected. Its heart rate and sleep values and unreviewed workouts were deleted.`
    : `${name} is disconnected. The data already added stays.`;
}
export function disconnectError(name: string): string {
  return `Couldn't disconnect ${name}. Please try again.`;
}

// Deleting one provider's stored heart rate and sleep values (DELETE /recovery?source_app=), also
// after disconnecting or while the connection isn't available.
export function deleteValuesAction(name: string): string {
  return `Delete ${name} heart rate and sleep values`;
}
export function deleteValuesHeading(name: string): string {
  return `Delete ${name} heart rate and sleep values?`;
}
export function deleteValuesText(name: string): string {
  return `Deletes the resting heart rate, heart rate variability and sleep values from ${name}. Your workouts and logged sessions stay. They can't be brought back.`;
}
export const DELETE_VALUES_CONFIRM = "Yes, delete them";
export function deleteValuesDone(name: string): string {
  return `Deleted your ${name} heart rate and sleep values.`;
}
export function deleteValuesError(name: string): string {
  return `Couldn't delete the ${name} values. Please try again.`;
}

export const CONNECTIONS_FETCH_ERROR = "Couldn't fetch your connected apps. Please try again.";
export const CONNECTIONS_LOADING = "Fetching your connected apps";
export const TRY_AGAIN = "Try again";
