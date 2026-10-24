/**
 * Copy for the sport picker (signup and /you, Phase 7). Follows docs/SAFETY_AND_LANGUAGE.md: a
 * sport choice only changes which screens and examples are shown, so nothing here talks about
 * load, numbers or the body.
 */

/** Up to this many other sports (docs/API.md "Signup": `secondary_sports` max 5). */
export const MAX_SECONDARY_SPORTS = 5;

export const PRIMARY_SPORT_LABEL = "Main sport";
export const PRIMARY_SPORT_PLACEHOLDER = "Choose your main sport";
export const PRIMARY_SPORT_REQUIRED = "Choose your main sport.";
export const PRIMARY_SPORT_INVALID = "Choose one of the sports in the list.";

export const SECONDARY_SPORTS_LABEL = "Other sports you train";
export const SECONDARY_SPORTS_HINT = `Optional. Pick up to ${String(MAX_SECONDARY_SPORTS)}.`;
export const SECONDARY_SPORTS_TOO_MANY = `Pick up to ${String(MAX_SECONDARY_SPORTS)} other sports.`;
export const SECONDARY_SPORTS_INVALID = "One of the other sports isn't in the list.";

/**
 * Shown for `422 sports_conflict` from signup or `PATCH /auth/profile`, and for the same clash
 * found on the device before anything is sent (docs/API.md "Errors"). Same wording as the API.
 */
export const SPORTS_CONFLICT_MESSAGE = "Your main sport is already covered. Pick other sports as secondary sports.";

// /you, "Your sports" section.
export const SPORTS_HEADING = "Your sports";
export const SPORTS_NOTE =
  "Your sports choose which screens and examples you see. Sessions you have already logged keep their own sport.";
export const SPORTS_SAVE = "Save sports";
export const SPORTS_SAVED = "Sports saved.";
export const SPORTS_SAVE_ERROR = "Couldn't save your sports. Please try again.";
export const SPORTS_UNCHANGED = "Nothing to save yet: your sports are as shown.";
