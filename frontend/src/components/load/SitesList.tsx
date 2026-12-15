import type { SiteSummary } from "@/lib/api/types";
import { SITES_CAPTION, SITES_HEADING, SITE_BASIS_WORDS, formatSiteLastWeek, formatSiteValue } from "@/lib/load/sites";
import { ScienceLink } from "./ScienceLink";

type SitesListProps = {
  /** `WeeklySummary.sites` (`weekSites`): own view only. Empty renders nothing. */
  sites: readonly SiteSummary[];
  className?: string;
};

/**
 * The second layer of Body, Detailed (docs/DESIGN.md 16.20): joint, tendon and bone sites as a
 * plain list. Each site is its name and its counts, this week beside last week, with where each
 * count comes from in words. No colour scale, no level word, no bar and no percentage: a count
 * is what was done, not an estimate of what a tendon took. Two columns from `lg`.
 */
export function SitesList({ sites, className }: SitesListProps) {
  if (sites.length === 0) return null;
  return (
    <section aria-labelledby="sites-heading" className={`flex flex-col gap-3 ${className ?? ""}`} data-testid="sites-list">
      <div className="flex flex-col gap-1">
        <h2 id="sites-heading" className="text-lg font-bold">
          {SITES_HEADING}
        </h2>
        <p className="text-[13px] leading-[18px] text-muted">{SITES_CAPTION}</p>
      </div>
      <ul className="grid grid-cols-1 gap-x-10 gap-y-4 lg:grid-cols-2">
        {sites.map((site) => (
          <li key={site.id} className="flex flex-col gap-1 border-b border-border pb-3" data-site-id={site.id}>
            <h3 className="text-[15px] leading-5 font-medium">{site.name}</h3>
            <ul className="flex flex-col gap-0.5 text-sm">
              {site.facts.map((fact) => {
                const lastWeek = formatSiteLastWeek(fact);
                return (
                  <li key={fact.key} data-fact-key={fact.key} data-basis={fact.basis}>
                    <span className="text-muted">{fact.label}:</span> <span className="font-medium tabular-nums">{formatSiteValue(fact)}</span>{" "}
                    <span className="text-muted">
                      ({SITE_BASIS_WORDS[fact.basis]}){lastWeek ? <span className="tabular-nums"> · {lastWeek}</span> : null}
                    </span>
                  </li>
                );
              })}
            </ul>
          </li>
        ))}
      </ul>
      <ScienceLink anchor="joints-tendons-bone" />
    </section>
  );
}
