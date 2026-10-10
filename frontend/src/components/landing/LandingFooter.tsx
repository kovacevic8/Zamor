import { LANDING_ANCHORS, LANDING_COPY } from "./copy";

const LINK_CLASS = "inline-flex min-h-11 items-center text-sm font-semibold text-foreground hover:text-accent";

/** docs/DESIGN.md section 8.8: wordmark, Features, Privacy (the trust cards), copyright. */
export function LandingFooter() {
  const { footer, nav, wordmark } = LANDING_COPY;
  return (
    <footer className="border-t border-border">
      <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-6">
        <p className="landing-display text-lg">{wordmark}</p>
        <nav aria-label={footer.label}>
          <ul className="flex items-center gap-6">
            <li>
              <a href={`#${LANDING_ANCHORS.features}`} className={LINK_CLASS}>
                {nav.features}
              </a>
            </li>
            <li>
              <a href={`#${LANDING_ANCHORS.privacy}`} className={LINK_CLASS}>
                {nav.privacy}
              </a>
            </li>
          </ul>
        </nav>
        <p className="text-sm text-muted">{footer.copyright}</p>
      </div>
    </footer>
  );
}
