"use client";

import { Sheet } from "@/components/load/Sheet";
import { Button, ErrorMessage, Spinner } from "@/components/ui";
import { approveRecord } from "@/lib/api/endpoints";
import type { RecordOut } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { useMutation } from "@/lib/phase3/hooks";
import {
  ACTION_ERROR,
  CANCEL_LABEL,
  COACHES_SEE_ONLY,
  CONFIRM_SHARE_LABEL,
  FIELD_LABELS,
  NOT_ELIGIBLE_MESSAGE,
  NO_CLINICAL_NOTE_LINE,
  SHARE_DIALOG_TITLE,
  SHARE_FIELDS_HEADING,
  SHARE_LINES_HEADING,
  SHARE_RECIPIENTS_HEADING,
  SUMMARY_CHANGED,
  SUMMARY_PERIOD_PASSED,
  VERSION_CONFLICT,
  sharePeriodLine,
} from "@/lib/records/copy";
import { useSharePreview } from "@/lib/records/hooks";
import { roleLabel } from "@/lib/sharing/copy";

function describeApproveError(_status: number, code: string): string | null {
  if (code === "summary_changed") return SUMMARY_CHANGED;
  if (code === "record_version_conflict") return VERSION_CONFLICT;
  if (code === "invalid_summary_period") return SUMMARY_PERIOD_PASSED;
  return null;
}

/**
 * The restriction-summary share dialog (ROADMAP 7b item 5, P7-D5, P7-D11): before a summary
 * draft is approved, the author sees exactly who will see it (names and roles from
 * `GET /records/{id}/share-preview`), which fields, the lines and the end date, and that
 * coaches see only these lines. Approving sends back exactly what was shown; if anything
 * changed meanwhile the API answers `409 summary_changed` and the preview is read again.
 */
export function ShareDialog({ record, open, onClose, onApproved }: { record: RecordOut; open: boolean; onClose: () => void; onApproved: (record: RecordOut) => void }) {
  const preview = useSharePreview(open ? record.id : null);
  const approve = useMutation(approveRecord, ACTION_ERROR, describeApproveError);
  const data = preview.data;

  async function confirm() {
    if (!data) return;
    const result = await approve.run(record.id, {
      version: data.version,
      share: { recipient_user_ids: data.recipients.map((recipient) => recipient.user_id), effective_from: data.effective_from, ends_at: data.ends_at },
    });
    // On a refusal the preview is read again, so what is shown is what would be shared now.
    if (result) onApproved(result);
    else preview.reload();
  }

  return (
    <Sheet open={open} title={SHARE_DIALOG_TITLE} onClose={onClose}>
      <div className="flex flex-col gap-4 pb-2" data-testid="share-dialog">
        {preview.loading ? <Spinner label="Fetching who will see it" /> : null}
        {preview.error ? <ErrorMessage>{preview.error}</ErrorMessage> : null}
        {data ? (
          <>
            <p className="rounded-card bg-primary-soft px-3 py-2 text-sm font-semibold" data-testid="coaches-see-only">
              {COACHES_SEE_ONLY}
            </p>
            <section aria-labelledby="share-recipients-heading" className="flex flex-col gap-1">
              <h3 id="share-recipients-heading" className="text-sm font-semibold">
                {SHARE_RECIPIENTS_HEADING}
              </h3>
              <ul className="flex flex-col gap-1" aria-label={SHARE_RECIPIENTS_HEADING} data-testid="share-recipients">
                {data.recipients.map((recipient) => (
                  <li key={recipient.user_id} className="text-sm">
                    {recipient.display_name ?? "A deleted account"} · {roleLabel(recipient.role)}
                  </li>
                ))}
              </ul>
            </section>
            <section aria-labelledby="share-fields-heading" className="flex flex-col gap-1">
              <h3 id="share-fields-heading" className="text-sm font-semibold">
                {SHARE_FIELDS_HEADING}
              </h3>
              <ul className="list-disc pl-5 text-sm" aria-label={SHARE_FIELDS_HEADING} data-testid="share-fields">
                {data.fields_shown.map((field) => (
                  <li key={field}>{FIELD_LABELS[field]}</li>
                ))}
              </ul>
              <p className="text-sm text-muted">{NO_CLINICAL_NOTE_LINE}</p>
            </section>
            <section aria-labelledby="share-lines-heading" className="flex flex-col gap-1">
              <h3 id="share-lines-heading" className="text-sm font-semibold">
                {SHARE_LINES_HEADING}
              </h3>
              <ol className="list-decimal pl-5 text-sm" data-testid="share-lines">
                {data.lines.map((line, index) => (
                  <li key={index}>{line}</li>
                ))}
              </ol>
              <p className="text-sm" data-testid="share-period">
                {sharePeriodLine(formatDate(data.effective_from), formatDate(data.ends_at))}
              </p>
            </section>
            {!data.all_recipients_eligible ? <ErrorMessage>{NOT_ELIGIBLE_MESSAGE}</ErrorMessage> : null}
            {approve.error ? <ErrorMessage>{approve.error}</ErrorMessage> : null}
            <div className="flex flex-wrap gap-2">
              <Button loading={approve.busy} disabled={!data.all_recipients_eligible} onClick={() => void confirm()}>
                {CONFIRM_SHARE_LABEL}
              </Button>
              <Button variant="secondary" disabled={approve.busy} onClick={onClose}>
                {CANCEL_LABEL}
              </Button>
            </div>
          </>
        ) : null}
      </div>
    </Sheet>
  );
}
