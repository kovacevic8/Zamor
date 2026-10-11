import { useId } from "react";
import { Spinner } from "@/components/ui";
import { TOGGLE_LABEL, TOGGLE_OFF, TOGGLE_ON } from "@/lib/ask/copy";
import { cn } from "@/lib/cn";

type OptInSwitchProps = {
  checked: boolean;
  busy: boolean;
  onChange: (next: boolean) => void;
  describedBy?: string;
};

/** The Ask Zamor on/off switch: `role="switch"`, 44px tall, state as a word and a thumb position. */
export function OptInSwitch({ checked, busy, onChange, describedBy }: OptInSwitchProps) {
  const labelId = useId();
  return (
    <div className="flex min-h-11 items-center justify-between gap-3">
      <span id={labelId} className="text-base font-semibold">
        {TOGGLE_LABEL}
      </span>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-labelledby={labelId}
        aria-describedby={describedBy}
        aria-busy={busy || undefined}
        disabled={busy}
        onClick={() => onChange(!checked)}
        className="inline-flex min-h-11 items-center gap-2 rounded-full px-1 disabled:opacity-60"
        data-testid="ask-opt-in-switch"
      >
        <span className="text-sm font-semibold">{checked ? TOGGLE_ON : TOGGLE_OFF}</span>
        <span
          aria-hidden="true"
          className={cn(
            "relative inline-block h-7 w-12 rounded-full border transition-colors",
            checked ? "border-primary bg-primary" : "border-border bg-surface-muted",
          )}
        >
          <span
            className={cn(
              "absolute top-0.5 h-5.5 w-5.5 rounded-full bg-surface shadow-card transition-transform",
              checked ? "translate-x-5.5" : "translate-x-0.5",
            )}
          />
        </span>
        {busy ? <Spinner size="sm" label="Saving" /> : null}
      </button>
    </div>
  );
}
