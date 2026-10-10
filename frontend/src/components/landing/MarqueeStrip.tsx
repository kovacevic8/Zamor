import { LANDING_COPY } from "./copy";

function Items({ hidden }: { hidden?: boolean }) {
  return (
    <ul
      className="flex shrink-0 items-center gap-6 pr-6 text-base font-black tracking-wide whitespace-nowrap uppercase"
      aria-hidden={hidden || undefined}
    >
      {LANDING_COPY.strip.map((item) => (
        <li key={item} className="flex items-center gap-6">
          <span>{item}</span>
          <span aria-hidden="true">·</span>
        </li>
      ))}
    </ul>
  );
}

/**
 * The lime sports strip (docs/DESIGN.md section 8.3). The list is real content once; the
 * second copy only makes the loop seamless and is hidden from assistive tech. Motion stops
 * under prefers-reduced-motion (landing.css).
 */
export function MarqueeStrip() {
  return (
    <div className="landing-marquee bg-accent py-3 text-accent-foreground">
      <div className="landing-marquee-track">
        <Items />
        <Items hidden />
      </div>
    </div>
  );
}
