/**
 * Every string of the launch-final account screens (L5): the signup legal checkbox, email
 * verification (banner, gate notice, /verify-email), password reset (/forgot-password,
 * /reset-password), email change (/you settings, /confirm-email-change) and the display name
 * setting. In one place so the safety review and the banned-wording scan see all of it
 * (docs/SAFETY_AND_LANGUAGE.md). Short sentences a 13-year-old can read. Server messages for
 * documented codes are mirrored here (docs/API.md "Errors") so the screens never depend on the
 * wording a response happens to carry.
 *
 * /you and the auth pages are checked by the e2e no-load-wording rule: nothing here may contain
 * "load" (so never "download", "reload" or "upload").
 */
import { APP_NAME } from "@/lib/brand";

// --- Signup: legal acceptance -------------------------------------------------------------------

export const LEGAL_AGREE_PREFIX = "I agree to the";
export const LEGAL_TERMS_LINK = "Terms";
export const LEGAL_AND = "and the";
export const LEGAL_PRIVACY_LINK = "Privacy notice";
export const NEW_TAB_NOTE = "(opens in a new tab)";
/** Client-side check: the box is not ticked. */
export const LEGAL_REQUIRED_ERROR = "Please agree to the Terms and the Privacy notice to create an account.";
/** `422 legal_not_accepted`: the documents changed while the form was open; versions are fetched again. */
export const LEGAL_CHANGED_ERROR =
  "Our Terms or Privacy notice changed while you were signing up. Please read them again and tick the box to continue.";
/** `GET /legal` failed: signup can't be sent without the current versions. */
export const LEGAL_UNAVAILABLE_ERROR = `Couldn't reach ${APP_NAME} to check the current Terms. Check your connection and try again.`;

// --- Signup closed (`SIGNUPS_OPEN=false`, docs/API.md "`POST /auth/signup`") --------------------

/** Shown instead of the signup form while new accounts are closed. */
export const SIGNUPS_CLOSED_TITLE = `${APP_NAME} isn't open for new accounts yet`;
export const SIGNUPS_CLOSED_BODY =
  "Leave your email on the early-access list and you'll hear when accounts open. If you already have an account, you can log in as usual.";
export const SIGNUPS_CLOSED_LINK_LABEL = "Join the early-access list";
export const SIGNUPS_CLOSED_HREF = "/#early-access";

// --- Display names (signup and settings) --------------------------------------------------------

/** `422 display_name_not_allowed` (docs/API.md "Display names"). */
export const DISPLAY_NAME_NOT_ALLOWED =
  "Names can't include contact details like phone numbers, emails or social handles.";

// --- Email verification -------------------------------------------------------------------------

export const VERIFY_BANNER_TEXT = "Confirm your email to share or connect apps.";
export const RESEND_LABEL = "Resend email";

export function resendSent(email: string | null): string {
  return email ? `We sent a new link to ${email}. It works for 24 hours.` : "We sent a new link. It works for 24 hours.";
}
/** `429 rate_limited` on resend, change email and the reset request. */
export const TOO_MANY_EMAILS = "Too many emails requested. Please try again later.";
/** `503 email_unavailable`. */
export const EMAIL_UNAVAILABLE = "We couldn't send the email just now. Please try again in a few minutes.";
export const RESEND_FAILED = "Couldn't send the email. Please try again.";

/** Shown in place of the error on a gated action (`403 email_not_verified`). */
export const GATE_TITLE = "Confirm your email first";
export const GATE_TEXT = "Open the link we emailed you, or ask for a new one.";

export const VERIFY_TITLE = "Confirm your email";
export const VERIFY_INTRO = "Tap the button to confirm this is your email address.";
export const VERIFY_BUTTON = "Confirm my email";
export const VERIFY_CHECKING = "Confirming your email…";
export const VERIFY_DONE_TITLE = "Email confirmed";
export const VERIFY_DONE_TEXT = "Thanks. You can now share with others and connect apps.";
export const CONTINUE_LABEL = `Continue to ${APP_NAME}`;

/** `400 invalid_token` and a link without a token: one answer. */
export const LINK_INVALID_TITLE = "This link doesn't work";
export const LINK_INVALID_TEXT = "This link is invalid or has expired. Please ask for a new one.";
export const VERIFY_ASK_NEW = "Ask for a new link in your account settings";

// --- Password reset -----------------------------------------------------------------------------

export const FORGOT_LINK = "Forgot password?";
export const FORGOT_TITLE = "Reset your password";
export const FORGOT_INTRO = "We'll email you a link to choose a new password.";
export const FORGOT_SUBMIT = "Send link";
export const FORGOT_SENT_TITLE = "Check your email";
/** Always the same after a `202`: never says whether an account exists. */
export const FORGOT_SENT_TEXT =
  "If an account uses that email, we've sent it a link to reset your password. The link works for 30 minutes.";
export const FORGOT_FAILED = "Couldn't send the link. Please try again.";
export const BACK_TO_LOGIN = "Back to log in";

export const RESET_TITLE = "Choose a new password";
export const RESET_INTRO = "After this, you'll be logged out on every device. Log in again with your new password.";
export const NEW_PASSWORD_LABEL = "New password";
export const RESET_SUBMIT = "Save new password";
export const RESET_FAILED = "Couldn't save your new password. Please try again.";
export const RESET_ASK_NEW = "Ask for a new link";
/** `/login?reset=1` after a successful reset. */
export const RESET_DONE_NOTICE = "Your password is changed and you're logged out everywhere. Log in with your new password.";

// --- Account settings on /you -------------------------------------------------------------------

export const ACCOUNT_HEADING = "Account";
export const EMAIL_LABEL = "Email";
export const EMAIL_CONFIRMED = "Confirmed";
export const EMAIL_NOT_CONFIRMED = "Not confirmed yet";

export const CHANGE_EMAIL_OPEN = "Change email";
export const CHANGE_EMAIL_HEADING = "Change your email";
export const NEW_EMAIL_LABEL = "New email";
export const CURRENT_PASSWORD_LABEL = "Current password";
export const CURRENT_PASSWORD_HINT = "To check it's really you.";
export const CHANGE_EMAIL_SUBMIT = "Send confirmation link";
export const CANCEL_LABEL = "Cancel";

export function changeEmailSent(newEmail: string): string {
  return `We sent a link to ${newEmail}. Your email changes when you open it. The link works for 24 hours.`;
}
/** `400 wrong_password`. */
export const WRONG_PASSWORD = "That password isn't right.";
/** `422 email_unchanged`. */
export const EMAIL_UNCHANGED = "That's already the email address on your account.";
export const CHANGE_EMAIL_RATE_LIMITED = "Too many attempts. Please try again in a few minutes.";
export const CHANGE_EMAIL_FAILED = "Couldn't change your email. Please try again.";

export const NAME_HEADING = "Name";
export const NAME_LABEL = "Your name";
export const NAME_HINT = "What we'll call you in the app. Others you share with see it too.";
export const NAME_SAVE = "Save name";
export const NAME_SAVED = "Name saved.";
export const NAME_FAILED = "Couldn't save your name. Please try again.";

// --- /confirm-email-change ----------------------------------------------------------------------

export const CONFIRM_CHANGE_TITLE = "Change your email";
export const CONFIRM_CHANGE_INTRO = "Tap the button to make this new address your account's email.";
export const CONFIRM_CHANGE_BUTTON = "Confirm new email";
export const CONFIRM_CHANGE_CHECKING = "Changing your email…";
export const CONFIRM_CHANGE_DONE_TITLE = "Email changed";
export const CONFIRM_CHANGE_DONE_TEXT = "Your account now uses your new email address. Use it the next time you log in.";
/** `409 email_taken`. */
export const CONFIRM_CHANGE_TAKEN = "That email address can't be used. Please choose a different one.";
export const GO_TO_ACCOUNT = "Go to your account";

// --- Signup: how the account will be used (Phase 7b) --------------------------------------------

export const PRIMARY_USE_LEGEND = `How will you use ${APP_NAME}?`;
export const PRIMARY_USE_HINT = "This only picks your home screen. Every account can log its own training.";
/** One short line under each choice. */
export const PRIMARY_USE_DESCRIPTIONS = {
  athlete: "Log your own training and see your week.",
  staff: "Support athletes who choose to share with you.",
  guardian: "Approve who sees your child's training.",
} as const;
/** `403 adults_only` at signup: a person under 18 chose coach / staff or parent / guardian. */
export const PRIMARY_USE_ADULTS_ONLY =
  "Coach, staff and parent accounts are for people aged 18 or over. Choose “As an athlete” to continue.";
