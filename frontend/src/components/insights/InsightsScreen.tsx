"use client";

import { Button, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { formatDate } from "@/lib/format";
import { useAssociations } from "@/lib/integrations/hooks";
import { INSIGHTS_INTRO, INSIGHTS_TITLE, engineLine, periodLine } from "@/lib/insights/copy";
import { AssociationCard } from "./AssociationCard";

/** "Patterns in your data" (`/insights`, Phase 6, AC6.5): the four catalogue associations, each with n. */
export function InsightsScreen() {
  const associations = useAssociations();
  const data = associations.data;

  return (
    <div className="flex flex-col gap-4">
      <PageTitle>{INSIGHTS_TITLE}</PageTitle>
      <p className="text-sm text-muted">{INSIGHTS_INTRO}</p>
      {data ? <p className="text-sm">{periodLine(formatDate(data.first_date), formatDate(data.last_date))}</p> : null}

      {associations.loading ? (
        <div className="flex justify-center py-6">
          <Spinner label="Fetching your patterns" />
        </div>
      ) : null}
      {associations.error ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{associations.error}</ErrorMessage>
          <div>
            <Button variant="secondary" onClick={associations.reload}>
              Try again
            </Button>
          </div>
        </div>
      ) : null}

      {data ? (
        <ul aria-label={INSIGHTS_TITLE} className="flex flex-col gap-3">
          {data.items.map((item) => (
            <AssociationCard key={item.analysis_id} item={item} />
          ))}
        </ul>
      ) : null}
      {data ? <p className="text-xs text-muted">{engineLine(data.engine_version)}</p> : null}
    </div>
  );
}
