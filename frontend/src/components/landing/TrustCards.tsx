import { LANDING_ANCHORS, LANDING_COPY } from "./copy";

/** docs/DESIGN.md section 8.6: the three trust cards, verbatim. The footer's Privacy link lands here. */
export function TrustCards() {
  const { trust } = LANDING_COPY;
  return (
    <section
      id={LANDING_ANCHORS.privacy}
      aria-labelledby="trust-heading"
      className="mx-auto w-full max-w-6xl px-4 py-12"
    >
      <h2 id="trust-heading" className="sr-only">
        {trust.heading}
      </h2>
      <ol className="grid gap-4 md:grid-cols-3">
        {trust.cards.map((card) => (
          <li key={card.number} className="flex flex-col gap-2 rounded-card bg-surface p-5 shadow-card">
            <p className="text-sm font-black text-accent tabular-nums">{card.number}</p>
            <h3 className="text-xl font-black italic tracking-tight">{card.title}</h3>
            <p className="text-base text-muted">{card.body}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}
