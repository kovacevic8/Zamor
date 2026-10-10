import { cn } from "@/lib/cn";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";

/** A still of the app's Simple / Detailed toggle; decorative, the card's heading carries the word. */
function ToggleStill({ active }: { active: "simple" | "detailed" }) {
  const { simpleDetailed } = LANDING_COPY;
  return (
    <div aria-hidden="true" className="inline-flex self-start rounded-full bg-surface-muted p-1 text-xs font-semibold">
      {(["simple", "detailed"] as const).map((mode) => (
        <span
          key={mode}
          className={cn("rounded-full px-3 py-1.5", active === mode ? "bg-background text-foreground" : "text-muted")}
        >
          {simpleDetailed[mode].title}
        </span>
      ))}
    </div>
  );
}

/** docs/DESIGN.md section 8.5. */
export function SimpleDetailed() {
  const { simpleDetailed } = LANDING_COPY;
  return (
    <section
      id={LANDING_ANCHORS.simpleDetailed}
      aria-labelledby="simple-detailed-heading"
      className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-12"
    >
      <h2 id="simple-detailed-heading" className="landing-display text-3xl sm:text-5xl">
        {simpleDetailed.title}
      </h2>
      <div className="grid gap-4 md:grid-cols-2">
        {(["simple", "detailed"] as const).map((mode) => (
          <article key={mode} className="flex flex-col gap-3 rounded-card bg-surface p-5 shadow-card">
            <ToggleStill active={mode} />
            <h3 className="text-xl font-black italic tracking-tight">{simpleDetailed[mode].title}</h3>
            <p className="text-base text-muted">{simpleDetailed[mode].body}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
