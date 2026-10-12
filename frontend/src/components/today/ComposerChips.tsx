import { Chip } from "@/components/ui";

type ComposerChipsProps = {
  /** The most recent saved phrases (at most three); each inserts itself into the text. */
  phrases: readonly string[];
  onSameAsLastTime: () => void;
  onInsertPhrase: (phrase: string) => void;
  disabled?: boolean;
  /** Disables only "Same as last time" (it sends); phrase chips just insert text. */
  sendDisabled?: boolean;
};

/** The text "Same as last time" sends; the backend replays the athlete's last saved session. */
export const SAME_AS_LAST_TIME_LABEL = "Same as last time";
export const SAME_AS_LAST_TIME_TEXT = "same as last time";
export const QUICK_LOG_LABEL = "Quick log";

/**
 * The chip row above the composer: "Same as last time" (sends straight away) and the three
 * most recent saved phrases (each appends its words to the text, where the athlete can keep
 * typing). Horizontal scroll on narrow screens; every chip is a 44px target.
 */
export function ComposerChips({
  phrases,
  onSameAsLastTime,
  onInsertPhrase,
  disabled = false,
  sendDisabled = false,
}: ComposerChipsProps) {
  return (
    <div role="group" aria-label={QUICK_LOG_LABEL} className="scrollbar-none -mx-4 flex gap-2 overflow-x-auto px-4">
      <Chip onClick={onSameAsLastTime} disabled={disabled || sendDisabled} className="shrink-0" data-testid="chip-same-as-last-time">
        {SAME_AS_LAST_TIME_LABEL}
      </Chip>
      {phrases.map((phrase) => (
        <Chip
          key={phrase}
          onClick={() => onInsertPhrase(phrase)}
          disabled={disabled}
          className="shrink-0"
          aria-label={`Insert “${phrase}”`}
          data-testid="chip-phrase"
        >
          {phrase}
        </Chip>
      ))}
    </div>
  );
}
