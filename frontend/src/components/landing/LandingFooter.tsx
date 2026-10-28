import Link from "next/link";
import { Wordmark } from "@/components/site/Wordmark";
import { INSTAGRAM_HANDLE, instagramUrl } from "@/lib/publicConfig";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";

const LINK_CLASS = "inline-flex min-h-11 items-center text-sm text-[#F4F1EC] opacity-85 transition-opacity hover:opacity-100";

type LandingFooterProps = {
  /** Defaults to the build-time `NEXT_PUBLIC_INSTAGRAM_HANDLE`; null hides the Instagram link. */
  instagramHandle?: string | null;
};

/**
 * The footer, continuing the dark early-access band (the reference's footer columns): wordmark
 * and tagline; the section links (How it works, Features, Privacy); the privacy notice and terms
 * pages and the campaign's Instagram account when configured; the copyright line.
 */
export function LandingFooter({ instagramHandle = INSTAGRAM_HANDLE }: LandingFooterProps = {}) {
  const { footer, nav } = LANDING_COPY;
  return (
    <footer className="site-dark bg-[#0A110E] pb-10 text-[#F4F1EC]">
      <div className="mx-auto w-full max-w-[1320px] px-4 sm:px-8 lg:px-14">
        <div className="grid gap-10 border-t border-white/15 pt-12 sm:grid-cols-[minmax(0,1fr)_auto]">
          <div className="flex flex-col gap-3.5">
            <Wordmark />
            <p className="max-w-[260px] text-sm leading-[1.5] text-white/70">{footer.tagline}</p>
          </div>
          <nav aria-label={footer.label}>
            <ul className="grid grid-cols-2 gap-x-10 sm:grid-cols-[repeat(2,auto)] lg:gap-x-16">
              <li>
                <a href={`#${LANDING_ANCHORS.howItWorks}`} className={LINK_CLASS}>
                  {nav.howItWorks}
                </a>
              </li>
              <li>
                <Link href="/privacy" className={LINK_CLASS}>
                  {footer.privacyPolicy}
                </Link>
              </li>
              <li>
                <a href={`#${LANDING_ANCHORS.features}`} className={LINK_CLASS}>
                  {nav.features}
                </a>
              </li>
              <li>
                <Link href="/terms" className={LINK_CLASS}>
                  {footer.terms}
                </Link>
              </li>
              <li>
                <a href={`#${LANDING_ANCHORS.privacy}`} className={LINK_CLASS}>
                  {nav.privacy}
                </a>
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
        </div>
        <p className="site-mono mt-10 text-[11px] tracking-[0.04em] text-white/60">{footer.copyright}</p>
      </div>
    </footer>
  );
}
