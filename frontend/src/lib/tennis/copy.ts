/**
 * Athlete-facing copy for the Phase 4 tennis screens (matches, weather, tournaments and the
 * brief, equipment, serves, handedness, the surface factor). Rules
 * (docs/SAFETY_AND_LANGUAGE.md, docs/LOAD_MODEL.md sections 7-9): plain facts relative to the
 * athlete's own log; no advice; a split is never good or bad; serve counts are never compared
 * with a "safe" number; equipment copy never mentions wear or the body. The surface multipliers
 * and side shares are flagged as unreviewed expert estimates wherever they appear.
 */

/** The flag next to every surface multiplier and dominant-side share (PROGRESS.md 2026-10-10). */
export const EXPERT_ESTIMATE_NOTE = "expert estimate, not yet reviewed";

// --- Matches ---------------------------------------------------------------------------------

export const MATCHES_HEADING = "Matches";
export const NO_MATCHES_MESSAGE = "No matches recorded for this session.";
export const ADD_MATCH_LABEL = "Add a match";
export const SAVE_MATCH_LABEL = "Save match";
export const REMOVE_MATCH_LABEL = "Remove match";
export const DELETE_MATCH_LABEL = "Delete match";
export const SCORE_LABEL = "Score";
/** The API's score format (docs/API.md "Matches"), as a hint under the score input. */
export const SCORE_HINT = "For example 6-4 7-6(5), “ret” or “w/o”. Optional.";
/** In the one-line match summary when the athlete gave a result without a score (Phase 5 T0). */
export const NO_SCORE_SUMMARY = "no score";
export const RETIRED_BY_LABEL = "Who retired";
export const CLEAR_RETIRED_BY_LABEL = "Clear who retired";
export const SCORE_ERROR =
  "Enter 1 to 5 sets like 6-4 7-6(5), optionally ending in “ret”, or just “ret” or “w/o”.";
export const WALKOVER_ERROR = "A “w/o” score goes with the result Walkover. A walkover takes “w/o” or no score.";
export const RESULT_LABEL = "Result";
export const RESULT_REQUIRED_ERROR = "Choose a result.";
export const OPPONENT_LEVEL_LABEL = "Opponent level";
export const OPPONENT_LEVEL_HINT = "For example 4.5, UTR 8 or club.";
export const SELF_RATING_LABEL = "How you rated your play";
export const SELF_RATING_HINT = "1 = far from your usual · 10 = your best";
export const MATCH_SURFACE_LABEL = "Match surface";
export const TOO_MANY_MATCHES_MESSAGE = "A session can hold up to 10 matches.";
export const MATCH_SAVE_ERROR = "Couldn't save the match. Please try again.";
export const MATCH_DELETE_ERROR = "Couldn't delete the match. Please try again.";
// Match detail entered by hand (2026-12-04, migration 0030): format, games, singles or doubles.
export const MATCH_FORMAT_LABEL = "Format";
export const GAMES_PLAYED_LABEL = "Games played";
export const GAMES_PLAYED_HINT = "All games in the match, won and lost.";
export const GAMES_PLAYED_ERROR = "Enter games as a whole number from 0 to 200.";
export const SINGLES_OR_DOUBLES_LABEL = "Singles or doubles";
export const SINGLES_LABEL = "Singles";
export const DOUBLES_LABEL = "Doubles";

// --- Weather context -------------------------------------------------------------------------

export const CONDITIONS_HEADING = "Conditions";
export const NOT_SAID_LABEL = "Not said";
export const TEMPERATURE_LABEL = "Temperature";
export const HUMIDITY_LABEL = "Humidity";
export const INDOOR_LABEL = "Indoor or outdoor";
export const INDOOR_OPTION_LABEL = "Indoor";
export const OUTDOOR_OPTION_LABEL = "Outdoor";
export const NO_CONDITIONS_MESSAGE = "No conditions noted.";
export const CONDITIONS_SAVE_ERROR = "Couldn't save the conditions. Please try again.";

// --- Tournaments -----------------------------------------------------------------------------

export const TOURNAMENTS_HEADING = "Tournaments";
export const NO_TOURNAMENTS_MESSAGE = "No tournaments yet.";
export const ADD_TOURNAMENT_LABEL = "Add a tournament";
export const SAVE_TOURNAMENT_LABEL = "Save tournament";
export const EDIT_TOURNAMENT_LABEL = "Edit tournament";
export const DELETE_TOURNAMENT_LABEL = "Delete tournament";
export const TOURNAMENT_NAME_LABEL = "Name";
export const TOURNAMENT_START_LABEL = "First day";
export const TOURNAMENT_END_LABEL = "Last day";
export const TOURNAMENT_SURFACE_LABEL = "Surface";
export const TOURNAMENT_LOCATION_LABEL = "Location";
export const TOURNAMENT_NAME_ERROR = "Enter a name (up to 120 characters).";
export const TOURNAMENT_DATE_ERROR = "Enter a date.";
export const TOURNAMENT_ORDER_ERROR = "The last day can't be before the first day.";
export const TOURNAMENT_LENGTH_ERROR = "The last day can be at most 31 days after the first day.";
export const TOURNAMENT_LOCATION_ERROR = "Up to 120 characters.";
export const TOURNAMENT_SAVE_ERROR = "Couldn't save the tournament. Please try again.";
export const TOURNAMENT_DELETE_ERROR = "Couldn't delete the tournament. Please try again.";
export const TOURNAMENT_DELETE_CONFIRM =
  "Delete this tournament? Its matches stay with their sessions.";
export const TOURNAMENT_MATCHES_HEADING = "Matches";
export const TOURNAMENT_SESSIONS_HEADING = "Sessions during the tournament";
export const TOURNAMENT_NO_MATCHES = "No matches in these dates yet.";
export const TOURNAMENT_NO_SESSIONS = "No sessions logged in these dates yet.";

// --- Brief -----------------------------------------------------------------------------------

export const BRIEF_HEADING = "Before the tournament";
/** Said once above the brief: what it is and what it is not (docs/SAFETY_AND_LANGUAGE.md). */
export const BRIEF_INTRO = "Facts from your own log. Nothing here is advice.";
export const BRIEF_NO_SESSIONS = "No sessions logged in the 28 days before the tournament.";

// --- Equipment -------------------------------------------------------------------------------

export const EQUIPMENT_HEADING = "Equipment";
/**
 * Usage is all logged tennis since the item's date (sessions carry no equipment), so the note
 * says so plainly: the hours are not time spent with that particular item.
 */
export const EQUIPMENT_NOTE = "Hours are all the tennis you logged since each item's date, not time with that item.";
export const NO_EQUIPMENT_MESSAGE = "No equipment yet.";
export const ADD_EQUIPMENT_LABEL = "Add equipment";
export const SAVE_EQUIPMENT_LABEL = "Save equipment";
export const ADD_EVENT_LABEL = "Add a date";
export const SAVE_EVENT_LABEL = "Save date";
export const RETIRE_LABEL = "Retire";
export const DELETE_EQUIPMENT_LABEL = "Delete";
export const EQUIPMENT_NAME_LABEL = "Name";
export const EQUIPMENT_KIND_LABEL = "Kind";
export const EQUIPMENT_MODEL_LABEL = "Model";
export const EQUIPMENT_STRING_LABEL = "String";
export const EQUIPMENT_TENSION_LABEL = "Tension";
export const EQUIPMENT_TENSION_UNIT_LABEL = "Unit";
export const EQUIPMENT_SIZE_LABEL = "Size";
export const EQUIPMENT_STARTED_LABEL = "Started using on";
export const EVENT_KIND_LABEL = "What happened";
export const EVENT_DATE_LABEL = "Date";
export const EVENT_NOTE_LABEL = "Note";
export const EQUIPMENT_NAME_ERROR = "Enter a name (up to 80 characters).";
export const EQUIPMENT_TEXT_ERROR = "Up to 80 characters.";
export const EQUIPMENT_SIZE_ERROR = "Up to 20 characters.";
export const EQUIPMENT_TENSION_ERROR = "Enter a tension above 0 and up to 90.";
export const EVENT_DATE_ERROR = "Enter a date that is not in the future.";
export const EVENT_NOTE_ERROR = "Up to 300 characters.";
export const EQUIPMENT_SAVE_ERROR = "Couldn't save the equipment. Please try again.";
export const EQUIPMENT_EVENT_ERROR = "Couldn't save the date. Please try again.";
export const EQUIPMENT_DELETE_ERROR = "Couldn't delete the equipment. Please try again.";
export const EQUIPMENT_FETCH_ERROR = "Couldn't fetch your equipment. Please try again.";
export const NOT_IN_USE_LABEL = "Not in use";
export const NO_START_DATE_MESSAGE = "Add a date to count hours of tennis.";

// --- Serves ----------------------------------------------------------------------------------

export const SERVES_HEADING = "Serves";
export const SERVES_NOTE = "A count from your log, not a load estimate.";
export const NO_SERVES_MESSAGE =
  "No serves counted this week. Serves are counted from serve practice with a number, or a match with a number of serves.";

// --- Match play counts (2026-12-02, docs/DESIGN.md section 16.12) ------------------------------

export const MATCH_PLAY_HEADING = "Match play this week";
export const MATCH_PLAY_NOTE = "Counts from your log, not load estimates.";
export const SETS_LABEL = "Sets played";
export const MATCH_TIME_LABEL = "Match time";
export const ESTIMATED_SERVES_LABEL = "Match serves, estimated";
/** The label of a number the athlete gave. */
export const STATED_LABEL = "Stated";
/** The label of a number worked out from an assumption. */
export const ESTIMATE_LABEL = "Estimate";
export const SETS_BASIS = "from the scores of your matches";
/** Weekly games played (2026-12-04): the games the athlete entered on the week's matches, never worked out from a score. */
export const GAMES_BASIS = "as entered on your matches";
export const MATCH_TIME_BASIS = "from the duration of your match activities";
/** When a match duration did not come straight from the athlete's own report. */
export const MATCH_TIME_NOT_STATED = "Not all stated: a duration was assumed or imported";
export const ESTIMATE_NOT_ADDED = "It is not added to the serve count above. A serve count you give for a match replaces it.";

// --- Handedness setting (/you) ---------------------------------------------------------------

export const HANDEDNESS_HEADING = "Dominant hand";
/**
 * No screen shows a dominant-side split since the medical-biomechanics review (4.2, 2026-12-04);
 * the hand is still saved and the engine still reads sessions with it, so the note says only
 * that. /you is held to the no-load wording rule (e2e `checkScreen`).
 */
export const HANDEDNESS_NOTE = `Saved with your profile; used to read your sessions (${EXPERT_ESTIMATE_NOTE}).`;
export const HANDEDNESS_SAVE_ERROR = "Couldn't save your dominant hand. Please try again.";

// --- Backhand setting (/you, 2026-12-04) -------------------------------------------------------

export const BACKHAND_HEADING = "Backhand";
/** The backhand only words which arm a stroke is on; it is in no number. */
export const BACKHAND_NOTE = "Saved with your profile; used only to say which arm a stroke is on.";
export const BACKHAND_SAVE_ERROR = "Couldn't save your backhand. Please try again.";
