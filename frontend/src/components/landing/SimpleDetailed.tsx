import { cn } from "@/lib/cn";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";
import { DisplayHeading, SectionLabel, Wrap } from "./Sections";

/** A still of the app's Simple / Detailed toggle; decorative, the card's heading carries the word. */
function ToggleStill({ active }: { active: "simple" | "detailed" }) {
  const { simpleDetailed } = LANDING_COPY;
  return (
    <div aria-hidden="true" className="inline-flex self-start rounded-full bg-surface-muted p-1 text-xs font-medium">
      {(["simple", "detailed"] as const).map((mode) => (
        <span
          key={mode}
          className={cn("rounded-full px-3.5 py-1.5", active === mode ? "bg-[#0F1F1A] text-[#F4F1EC]" : "text-muted")}
        >
          {simpleDetailed[mode].title}
        </span>
      ))}
    </div>
  );
}

/** A decorative sketch of each view: one block (Simple) or a grid of small rows (Detailed). */
function ViewSketch({ mode }: { mode: "simple" | "detailed" }) {
  if (mode === "simple") {
    return (
      <div aria-hidden="true" className="flex items-end gap-3">
        <span className="site-draw h-24 w-24 rounded-[20px] bg-[#0F1F1A]" />
        <span className="flex flex-1 flex-col gap-2">
          <span className="site-draw h-2 w-[80%] rounded-full bg-[#3D5A50]" />
          <span className="site-draw h-2 w-[55%] rounded-full bg-[#D2D8D3]" />
        </span>
      </div>
    );
  }
  const widths = [92, 78, 70, 64, 52, 40];
  return (
    <div aria-hidden="true" className="flex flex-col gap-2">
      {widths.map((width, index) => (
        <span key={width} className="flex items-center gap-2">
          <span className="h-2 w-10 rounded-full bg-[#D2D8D3]" />
          <span
            className={cn("site-draw h-2 rounded-full", index === 0 ? "bg-[#0F1F1A]" : "bg-[#3D5A50]")}
            style={{ width: `${String(width)}%` }}
          />
        </span>
      ))}
    </div>
  );
}

/** "06 / Two views": Simple or detailed. */
export function SimpleDetailed() {
  const { simpleDetailed } = LANDING_COPY;
  return (
    <section id={LANDING_ANCHORS.simpleDetailed} aria-labelledby="simple-detailed-heading" className="py-24 lg:py-36">
      <Wrap className="flex flex-col gap-10 lg:gap-14">
        <div className="site-reveal flex flex-col gap-5">
          <SectionLabel>{simpleDetailed.label}</SectionLabel>
          <DisplayHeading id="simple-detailed-heading" start={simpleDetailed.title} />
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          {(["simple", "detailed"] as const).map((mode) => (
            <article key={mode} className="site-card site-reveal flex flex-col gap-6 p-6 sm:p-8">
              <ToggleStill active={mode} />
              <ViewSketch mode={mode} />
              <div className="flex flex-col gap-2">
                <h3 className="text-2xl font-medium tracking-[-0.02em]">{simpleDetailed[mode].title}</h3>
                <p className="text-base leading-[1.55] text-muted">{simpleDetailed[mode].body}</p>
              </div>
            </article>
          ))}
        </div>
      </Wrap>
    </section>
  );
}
