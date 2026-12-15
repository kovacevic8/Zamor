import Link from "next/link";
import { SCIENCE_PATH } from "@/components/science/copy";
import { APP_NAME } from "@/lib/brand";
import { INSTAGRAM_HANDLE, instagramUrl } from "@/lib/publicConfig";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";
import { Zeta } from "./parts";

type LandingFooterProps = {
  /**
   * Where the landing page's sections are, for a footer shown on another page: `"/"` on the
   * Science page (`"/?site=1"` for a signed-in visitor, whom `/` alone sends to the app).
   * Default: this page.
   */
  home?: string;
  /** Defaults to the build-time `NEXT_PUBLIC_INSTAGRAM_HANDLE`; null hides the Instagram link. */
  instagramHandle?: string | null;
};

/**
 * 19. The footer, continuing the black closing band: the large wordmark, the section links, the
 * Science page, the privacy notice and terms pages (and the campaign's Instagram account when configured), what
 * Zamor is in one line, then the copyright line with a link back to the top.
 */
export function LandingFooter({ instagramHandle = INSTAGRAM_HANDLE, home = "" }: LandingFooterProps = {}) {
  const { footer, nav } = LANDING_COPY;
  return (
    <footer className="sec blk flush foot">
      <div className="rule">
        <div className="ft">
          <div className="wmx">
            <Zeta />
            {APP_NAME}
          </div>
          <nav aria-label={footer.label}>
            <div className="cl">
              <h3>{footer.columns.product}</h3>
              <a href={`${home}#${LANDING_ANCHORS.features}`}>{nav.features}</a>
              <a href={`${home}#${LANDING_ANCHORS.privacy}`}>{nav.privacy}</a>
              <Link href={SCIENCE_PATH}>{footer.science}</Link>
            </div>
            <div className="cl">
              <h3>{footer.columns.legal}</h3>
              <Link href="/privacy">{footer.privacyPolicy}</Link>
              <Link href="/terms">{footer.terms}</Link>
              {instagramHandle ? (
                <a href={instagramUrl(instagramHandle)} rel="noopener noreferrer">
                  {footer.instagram} @{instagramHandle}
                </a>
              ) : null}
            </div>
          </nav>
          <div className="cl wd">
            <h3>{footer.columns.about}</h3>
            <p style={{ paddingTop: 10 }}>{footer.tagline}</p>
          </div>
        </div>
        <div className="base">
          <span>{footer.copyright}</span>
          <a href={`#${LANDING_ANCHORS.top}`}>
            {footer.backToTop} <span aria-hidden="true">↑</span>
          </a>
        </div>
      </div>
    </footer>
  );
}
