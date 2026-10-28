import { ComingBlock, ComingTag } from "./Coming";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";
import { DisplayHeading, SectionLabel, Wrap } from "./Sections";

/** A small marker per row, so the rows differ by shape as well as by position (never colour alone). */
const MARKERS = [
  "h-2 w-2 rounded-full border-2 border-[#0F1F1A]",
  "h-2 w-2 rounded-full bg-[#0F1F1A]",
  "h-2 w-2 rounded-full bg-[#3D5A50]",
  "h-2 w-2 rounded-[2px] border-2 border-dashed border-[#4F5D57]",
  "h-0.5 w-2.5 bg-[#4F5D57]",
  "h-2 w-2 rotate-45 bg-[#4F5D57]",
] as const;

/**
 * "04 / Privacy" (the reference's trust section), the reason the shared record works: a sticky
 * heading on the left, the rows on the right. Rows about features still being built (teams,
 * clinical notes) are `ComingBlock`s with the label. The footer's and the nav's "Privacy" links
 * land here.
 */
export function TrustCards() {
  const { trust } = LANDING_COPY;
  return (
    <section
      id={LANDING_ANCHORS.privacy}
      aria-labelledby="trust-heading"
      className="bg-[#EAE5DC] py-24 lg:py-32"
    >
      <Wrap className="grid gap-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-[72px]">
        <div className="site-reveal flex flex-col gap-5 lg:sticky lg:top-10 lg:self-start">
          <SectionLabel>{trust.label}</SectionLabel>
          <DisplayHeading id="trust-heading" start={trust.titleStart} accent={trust.titleAccent} />
          <p className="max-w-[440px] text-base leading-[1.6] text-muted">{trust.body}</p>
        </div>
        <ol className="border-t border-[#CFC7BA]">
          {trust.cards.map((card, index) => {
            const className =
              "site-reveal grid gap-2 border-b border-[#CFC7BA] px-1 py-7 transition-colors hover:bg-[#143C33]/[0.04] sm:grid-cols-[170px_minmax(0,1fr)] sm:items-baseline sm:gap-6 sm:px-2";
            const content = (
              <>
                <p className="site-mono inline-flex items-center gap-2.5 text-[13px] tracking-[0.04em] uppercase">
                  <span className={MARKERS[index % MARKERS.length]} aria-hidden="true" />
                  <span>
                    {card.number} · {card.tag}
                  </span>
                </p>
                <div>
                  <h3 className="mb-1 text-xl leading-snug font-medium">{card.title}</h3>
                  <p className="text-[15px] leading-[1.5] text-muted">{card.body}</p>
                  {card.coming ? <ComingTag className="mt-3" /> : null}
                </div>
              </>
            );
            return card.coming ? (
              <ComingBlock as="li" key={card.number} className={className}>
                {content}
              </ComingBlock>
            ) : (
              <li key={card.number} className={className}>
                {content}
              </li>
            );
          })}
        </ol>
      </Wrap>
    </section>
  );
}
