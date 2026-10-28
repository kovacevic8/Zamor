import { LANDING_ANCHORS, LANDING_COPY, PRIVACY_CONTACT_EMAIL } from "./copy";
import { EarlyAccessForm } from "./EarlyAccessForm";
import { SectionLabel, Wrap } from "./Sections";

type EarlyAccessProps = {
  /** Defaults to the build-time `NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL`; null hides the removal note. */
  privacyContactEmail?: string | null;
};

/**
 * "09 / Early access" on the dark evergreen band (the reference's closing CTA): the large
 * heading, the form in a glass panel, the small print. The footer continues the band.
 */
export function EarlyAccess({ privacyContactEmail = PRIVACY_CONTACT_EMAIL }: EarlyAccessProps = {}) {
  const { earlyAccess } = LANDING_COPY;
  return (
    <section
      id={LANDING_ANCHORS.earlyAccess}
      aria-labelledby="early-access-heading"
      className="site-dark bg-[#0A110E] pt-24 pb-16 lg:pt-36 lg:pb-20"
    >
      <Wrap className="grid gap-10 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] lg:items-end lg:gap-16">
        <div className="site-reveal flex flex-col gap-6">
          <SectionLabel>{earlyAccess.label}</SectionLabel>
          <h2 id="early-access-heading" className="site-display text-5xl sm:text-6xl lg:text-[80px]">
            {earlyAccess.title}
          </h2>
          <p className="max-w-[520px] text-base leading-[1.6] text-muted sm:text-[17px]">{earlyAccess.body}</p>
        </div>
        <div className="site-reveal rounded-[28px] border border-white/15 bg-white/[0.04] p-5 sm:p-7">
          <EarlyAccessForm />
          <p className="mt-5 text-[13px] leading-[1.55] text-muted" data-testid="small-print">
            {earlyAccess.smallPrint.join(" · ")}
            {privacyContactEmail ? (
              <>
                {" "}
                {earlyAccess.removalNote}{" "}
                <a
                  href={`mailto:${privacyContactEmail}`}
                  className="font-medium text-foreground underline underline-offset-2 hover:no-underline"
                >
                  {privacyContactEmail}
                </a>
                .
              </>
            ) : null}
          </p>
        </div>
      </Wrap>
    </section>
  );
}
