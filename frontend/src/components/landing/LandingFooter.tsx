import Link from "next/link";
import { INSTAGRAM_HANDLE, instagramUrl } from "@/lib/publicConfig";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";

const LINK_CLASS = "inline-flex min-h-11 items-center text-sm font-semibold text-foreground hover:text-accent";

type LandingFooterProps = {
  /** Defaults to the build-time `NEXT_PUBLIC_INSTAGRAM_HANDLE`; null hides the Instagram link. */
  instagramHandle?: string | null;
};

/**
 * docs/DESIGN.md section 8.8: wordmark, Features, Privacy (the trust cards), the privacy policy
 * and terms pages, the campaign's Instagram account when configured, copyright.
 */
export function LandingFooter({ instagramHandle = INSTAGRAM_HANDLE }: LandingFooterProps = {}) {
  const { footer, nav, wordmark } = LANDING_COPY;
  return (
    <footer className="border-t border-border">
      <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-6">
        <p className="landing-display text-lg">{wordmark}</p>
        <nav aria-label={footer.label}>
          <ul className="flex flex-wrap items-center gap-x-6">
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
            <li>
              <Link href="/privacy" className={LINK_CLASS}>
                {footer.privacyPolicy}
              </Link>
            </li>
            <li>
              <Link href="/terms" className={LINK_CLASS}>
                {footer.terms}
              </Link>
            </li>
            {instagramHandle ? (
              <li>
                <a href={instagramUrl(instagramHandle)} className={LINK_CLASS} rel="noopener noreferrer">
                  {footer.instagram} @{instagramHandle}
                </a>
              </li>
            ) : null}
          </ul>
        </nav>
        <p className="text-sm text-muted">{footer.copyright}</p>
      </div>
    </footer>
  );
}
