type RememberPhraseToggleProps = {
  id: string;
  /** The athlete's words for the activity (`name_raw`). */
  phrase: string;
  /** The knowledge-base activity it now maps to, by display name. */
  activityName: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
};

export const REMEMBER_HINT = "Next time you write it, it's matched straight away.";

/** The label text, also used by tests: Remember “<phrase>” as <activity>. */
export function rememberLabel(phrase: string, activityName: string): string {
  return `Remember “${phrase}” as ${activityName}`;
}

/**
 * "Remember this" (AC3.1c): a checkbox, on by default, shown when the athlete has mapped an
 * activity to a knowledge-base entry. Saving the session then saves the phrase too.
 */
export function RememberPhraseToggle({ id, phrase, activityName, checked, onChange, disabled = false }: RememberPhraseToggleProps) {
  const hintId = `${id}-hint`;
  return (
    <div className="flex flex-col gap-0.5 rounded-chip bg-primary-soft px-3 py-2 text-sm" data-testid="remember-toggle">
      <label htmlFor={id} className="flex min-h-11 cursor-pointer items-center gap-3">
        <input
          id={id}
          type="checkbox"
          checked={checked}
          disabled={disabled}
          aria-describedby={hintId}
          onChange={(event) => onChange(event.target.checked)}
          className="h-5 w-5 shrink-0 accent-primary"
        />
        <span className="font-medium">{rememberLabel(phrase, activityName)}</span>
      </label>
      <p id={hintId} className="pl-8 text-xs text-muted">
        {REMEMBER_HINT}
      </p>
    </div>
  );
}
