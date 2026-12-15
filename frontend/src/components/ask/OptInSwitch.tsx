import { useId } from "react";
import { Spinner } from "@/components/ui";
import { TOGGLE_LABEL, TOGGLE_OFF, TOGGLE_ON } from "@/lib/ask/copy";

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
      <span id={labelId} className="font-medium">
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
        className="inline-flex min-h-11 items-center gap-2.5 rounded-full disabled:opacity-60"
        data-testid="ask-opt-in-switch"
      >
        <span className="text-[13px] leading-[18px]">{checked ? TOGGLE_ON : TOGGLE_OFF}</span>
        <span aria-hidden="true" className="app-toggle" />
        {busy ? <Spinner size="sm" label="Saving" /> : null}
      </button>
    </div>
  );
}
