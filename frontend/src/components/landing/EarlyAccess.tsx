import { LANDING_ANCHORS, LANDING_COPY, PRIVACY_CONTACT_EMAIL } from "./copy";
import { EarlyAccessForm } from "./EarlyAccessForm";

type EarlyAccessProps = {
  /** Defaults to the build-time `NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL`; null hides the removal note. */
  privacyContactEmail?: string | null;
};

/** docs/DESIGN.md section 8.7: "Want to try it early?", the form, the small print. */
export function EarlyAccess({ privacyContactEmail = PRIVACY_CONTACT_EMAIL }: EarlyAccessProps = {}) {
  const { earlyAccess } = LANDING_COPY;
  return (
    <section
      id={LANDING_ANCHORS.earlyAccess}
      aria-labelledby="early-access-heading"
      className="mx-auto w-full max-w-6xl px-4 py-12"
    >
      <div className="flex flex-col gap-3 rounded-card bg-surface p-6 shadow-card sm:p-10">
        <h2 id="early-access-heading" className="landing-display text-3xl sm:text-5xl">
          {earlyAccess.title}
        </h2>
        <p className="max-w-prose text-base text-muted sm:text-lg">{earlyAccess.body}</p>
        <EarlyAccessForm />
        <p className="mt-4 text-xs text-muted" data-testid="small-print">
          {earlyAccess.smallPrint.join(" · ")}
          {privacyContactEmail ? (
            <>
              {" "}
              {earlyAccess.removalNote}{" "}
              <a href={`mailto:${privacyContactEmail}`} className="font-semibold text-primary underline-offset-2 hover:underline">
                {privacyContactEmail}
              </a>
              .
            </>
          ) : null}
        </p>
      </div>
    </section>
  );
}
