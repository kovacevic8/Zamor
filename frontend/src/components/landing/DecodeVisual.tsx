import { cn } from "@/lib/cn";
import {
  EXAMPLE_DECODED_ACTIVITIES,
  EXAMPLE_DECODE_ACTION,
  EXAMPLE_DECODE_ASSUMPTION,
  EXAMPLE_DECODE_TEXT,
} from "@/lib/demo";
import { KB_CHIPS_NOTE, KB_TIER_CLASSES, KB_TIER_LABELS } from "@/lib/load/kb";
import { VISUAL_COPY } from "./copy";
import { PhoneFrame, ScreenHeader } from "./PhoneFrame";

/**
 * Static markup of the Decode screen (docs/DESIGN.md section 7) with the example session: the
 * athlete's sentence, one card per activity with movement chips and body-part chips in two
 * tiers by the knowledge-base weight (primary / secondary, never the level words), the stated
 * assumption. Nothing here is interactive; the primary button is decorative.
 */
export function DecodeVisual() {
  const { decode } = VISUAL_COPY;
  return (
    <PhoneFrame label={VISUAL_COPY.frames.decode}>
      <ScreenHeader title={decode.title} />
      <p className="rounded-card rounded-bl-sm bg-primary px-3 py-2 text-sm text-primary-foreground">
        &ldquo;{EXAMPLE_DECODE_TEXT}&rdquo;
      </p>
      <p aria-hidden="true" className="my-2 text-[11px] font-semibold tracking-wide text-muted uppercase">
        {decode.breadcrumb}
      </p>
      <ul className="flex flex-col gap-2" aria-label="Decoded activities">
        {EXAMPLE_DECODED_ACTIVITIES.map((activity) => (
          <li key={activity.name} className="rounded-card bg-surface p-3 shadow-card">
            <div className="flex items-baseline justify-between gap-2">
              <p className="text-sm font-bold">{activity.name}</p>
              <p className="shrink-0 text-right text-xs text-muted tabular-nums">{activity.quantities}</p>
            </div>
            <ul className="mt-2 flex flex-wrap gap-1" aria-label={`${activity.name}: movements`}>
              {activity.movements.map((movement) => (
                <li key={movement} className="rounded-chip bg-surface-muted px-2 py-0.5 text-[11px]">
                  {movement}
                </li>
              ))}
            </ul>
            <ul className="mt-1 flex flex-wrap gap-1" aria-label={`${activity.name}: body parts`}>
              {activity.bodyParts.map((part) => (
                <li
                  key={part.regionId}
                  className={cn("rounded-chip px-2 py-0.5 text-[11px] font-semibold", KB_TIER_CLASSES[part.tier])}
                  title={`${part.name}: ${KB_TIER_LABELS[part.tier].toLowerCase()} body part`}
                >
                  {part.name}
                  <span className="sr-only"> ({KB_TIER_LABELS[part.tier].toLowerCase()})</span>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-[11px] text-muted">{KB_CHIPS_NOTE}</p>
      <p className="mt-2 rounded-chip bg-accent-soft px-3 py-2 text-xs">{EXAMPLE_DECODE_ASSUMPTION}</p>
      <p
        aria-hidden="true"
        className="mt-3 rounded-button bg-primary py-2.5 text-center text-sm font-bold text-primary-foreground"
      >
        {EXAMPLE_DECODE_ACTION}
      </p>
    </PhoneFrame>
  );
}
