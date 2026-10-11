import Link from "next/link";
import { INSIGHTS_LINK, INSIGHTS_TITLE } from "@/lib/insights/copy";
import { RECOVERY_LINK, RECOVERY_TITLE } from "@/lib/recovery/copy";

export const MORE_HEADING = "More from your data";

const ROW = "flex min-h-11 items-center justify-between gap-2 rounded-card bg-surface px-4 py-3 text-sm shadow-card hover:bg-surface-muted";

/** Trends' links to Recovery and "Patterns in your data" (Phase 6); both are the owner's only. */
export function MoreFromYourData() {
  return (
    <section aria-labelledby="more-data-heading" className="flex flex-col gap-2">
      <h2 id="more-data-heading" className="text-lg font-bold">
        {MORE_HEADING}
      </h2>
      <Link href="/recovery" className={ROW}>
        <span className="flex flex-col">
          <span className="font-semibold">{RECOVERY_TITLE}</span>
          <span className="text-muted">{RECOVERY_LINK}</span>
        </span>
        <span aria-hidden="true">›</span>
      </Link>
      <Link href="/insights" className={ROW}>
        <span className="flex flex-col">
          <span className="font-semibold">{INSIGHTS_TITLE}</span>
          <span className="text-muted">{INSIGHTS_LINK}</span>
        </span>
        <span aria-hidden="true">›</span>
      </Link>
    </section>
  );
}
