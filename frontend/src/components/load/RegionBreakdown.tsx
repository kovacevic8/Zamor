import { Card } from "@/components/ui";
import { formatAu, formatPct, formatSessionCount } from "@/lib/load/format";
import { LOAD_TYPE_DESCRIPTIONS, loadTypeLabel, regionName } from "@/lib/load/regions";
import type { RegionSummary } from "@/lib/load/types";
import { LoadStat } from "./LoadStat";

type RegionBreakdownProps = {
  region: RegionSummary | null;
  onExplain: () => void;
};

export const PICK_A_REGION_MESSAGE =
  "Tap a region on the map or in the list to see what contributed to it.";

function Bar({ pct }: { pct: number }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-surface-muted" aria-hidden="true">
      <div
        className="h-full rounded-full bg-primary"
        style={{ width: `${String(Math.min(100, Math.max(0, pct)))}%` }}
      />
    </div>
  );
}

/** The selected region: total, split by load type, and which activities contributed. */
export function RegionBreakdown({ region, onExplain }: RegionBreakdownProps) {
  if (!region) {
    return (
      <Card as="section" aria-label="Region breakdown">
        <p className="text-sm text-muted">{PICK_A_REGION_MESSAGE}</p>
      </Card>
    );
  }

  const name = regionName(region.region_id, region.name);
  const total = region.total > 0 ? region.total : 1;
  const byType = Object.entries(region.by_load_type).sort(([, a], [, b]) => b - a);

  return (
    <Card as="section" aria-labelledby="region-breakdown-heading" className="flex flex-col gap-4">
      <div>
        <h2 id="region-breakdown-heading" className="text-lg font-semibold">
          {name}
        </h2>
        <p className="text-sm text-muted">From {formatSessionCount(region.sessions)} this week.</p>
      </div>

      <LoadStat
        label="Region total"
        value={region.total}
        confidence={region.confidence}
        onExplain={onExplain}
      />

      <section aria-labelledby="region-types-heading" className="flex flex-col gap-2">
        <h3 id="region-types-heading" className="text-sm font-semibold">
          By load type
        </h3>
        {byType.length === 0 ? (
          <p className="text-sm text-muted">No breakdown available.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {byType.map(([type, value]) => (
              <li key={type} className="flex flex-col gap-1 text-sm">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="font-medium" title={LOAD_TYPE_DESCRIPTIONS[type]}>
                    {loadTypeLabel(type)}
                  </span>
                  <span className="tabular-nums">
                    {formatAu(value)} · {formatPct((value / total) * 100)}
                  </span>
                </div>
                <Bar pct={(value / total) * 100} />
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="region-contributors-heading" className="flex flex-col gap-2">
        <h3 id="region-contributors-heading" className="text-sm font-semibold">
          What contributed
        </h3>
        {region.top_contributors.length === 0 ? (
          <p className="text-sm text-muted">No matched activities contributed.</p>
        ) : (
          <ol className="flex flex-col gap-2">
            {region.top_contributors.map((contributor) => (
              <li key={contributor.canonical_id} className="flex flex-col gap-1 text-sm">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="min-w-0 truncate font-medium">{contributor.name}</span>
                  <span className="shrink-0 tabular-nums">
                    {formatAu(contributor.value)} · {formatPct(contributor.pct)}
                  </span>
                </div>
                <Bar pct={contributor.pct} />
                <span className="text-xs text-muted">{formatSessionCount(contributor.sessions)}</span>
              </li>
            ))}
          </ol>
        )}
      </section>
    </Card>
  );
}
