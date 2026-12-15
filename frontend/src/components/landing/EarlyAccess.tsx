import { LANDING_ANCHORS, LANDING_COPY, PRIVACY_CONTACT_EMAIL } from "./copy";
import { EarlyAccessForm } from "./EarlyAccessForm";

type EarlyAccessProps = {
  /** Defaults to the build-time `NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL`; null hides the removal note. */
  privacyContactEmail?: string | null;
};

/**
 * 18. The closing call on black: the question in white with its line in grey, the real
 * early-access form (email, "I'm 13 or older", Join) and the small print: what is stored, for
 * how long and, once a contact is configured, how to be removed sooner.
 */
export function EarlyAccess({ privacyContactEmail = PRIVACY_CONTACT_EMAIL }: EarlyAccessProps = {}) {
  const { earlyAccess } = LANDING_COPY;
  return (
    <section className="sec blk" id={LANDING_ANCHORS.earlyAccess} aria-label={earlyAccess.title}>
      <h2 id="early-access-heading" className="h32 left820 rv">
        {earlyAccess.title} <span className="t2">{earlyAccess.body}</span>
      </h2>
      <EarlyAccessForm />
      <ul className="fine" data-testid="small-print">
        {earlyAccess.smallPrint.map((line, index) => (
          <li key={line}>
            {line}
            {privacyContactEmail && index === earlyAccess.smallPrint.length - 1 ? (
              <>
                {" "}
                {earlyAccess.removalNote} <a href={`mailto:${privacyContactEmail}`}>{privacyContactEmail}</a>.
              </>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}
