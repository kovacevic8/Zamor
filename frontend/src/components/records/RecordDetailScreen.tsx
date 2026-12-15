"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { todayIso } from "@/components/auth/validation";
import { useOptionalAthlete } from "@/components/layout/AthleteProvider";
import { InlineConfirm } from "@/components/sharing/SharingParts";
import { BackLink, StatusNote } from "@/components/teams/parts";
import { Button, EmptyState, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { approveRecord, archiveRecord, deleteRecordDraft, deleteRecordLineage } from "@/lib/api/endpoints";
import type { RecordOut } from "@/lib/api/types";
import { formatDate, formatInstantDate } from "@/lib/format";
import { SOURCE_LABELS } from "@/lib/labels";
import { useMutation } from "@/lib/phase3/hooks";
import {
  ACTION_ERROR,
  APPROVED_MESSAGE,
  APPROVE_LABEL,
  ARCHIVED_MESSAGE,
  ARCHIVE_LABEL,
  ARCHIVE_QUESTION,
  DELETE_DRAFT_LABEL,
  DELETE_DRAFT_QUESTION,
  DELETE_RECORD_LABEL,
  DELETE_RECORD_QUESTION,
  DRAFT_NOTE,
  DRAFT_SAVED,
  INVALID_STATE,
  KEEP_LABEL,
  LATEST_BADGE,
  MY_RECORD_TITLE,
  OUTSIDE_COPIES_NOTE,
  SUMMARY_DELETE_NOTE,
  RECORD_NOT_FOUND_TEXT,
  RECORD_NOT_FOUND_TITLE,
  REVISE_LABEL,
  VERSIONS_HEADING,
  VERSIONS_NOTE,
  VERSION_CONFLICT,
  WRITTEN_BY_PERSON,
  approvedLine,
  byLine,
  recordStatusLabel,
  recordTypeLabel,
  versionLine,
} from "@/lib/records/copy";
import { GATED_TYPES } from "@/lib/records/forms";
import { useRecord, useRecordCapabilities, useRecordVersions } from "@/lib/records/hooks";
import { useHydrated } from "@/lib/useHydrated";
import { RecordEditor } from "./RecordEditor";
import { ShareDialog } from "./ShareDialog";

function describeActionError(_status: number, code: string): string | null {
  if (code === "record_version_conflict") return VERSION_CONFLICT;
  if (code === "invalid_record_state") return INVALID_STATE;
  return null;
}

/** The body of one version: the note as written, or the summary's lines and period. */
export function RecordBody({ record }: { record: RecordOut }) {
  if (record.record_type === "restriction_summary") {
    const payload = record.payload;
    return (
      <div className="flex flex-col gap-2" data-testid="record-body">
        <ol className="list-decimal pl-5 text-sm">
          {payload.lines.map((line, index) => (
            <li key={index}>{line}</li>
          ))}
        </ol>
        <p className="text-sm text-muted">
          {formatDate(payload.effective_from)} – {formatDate(payload.ends_at)}
        </p>
        {payload.recipients ? (
          <p className="text-sm text-muted" data-testid="record-recipients">
            {payload.recipients.map((recipient) => recipient.display_name ?? "A deleted account").join(", ")}
          </p>
        ) : null}
      </div>
    );
  }
  return (
    <p className="text-sm whitespace-pre-wrap" data-testid="record-body">
      {record.payload.text}
    </p>
  );
}

type Confirming = "archive" | "delete-draft" | "delete-all" | null;

/**
 * `/records/[id]` (Phase 7b): one record version with its versions list and the actions the
 * caller may take: the author approves (a restriction summary through the share dialog),
 * writes a new version, archives or deletes a draft; the subject athlete deletes the whole
 * record for everyone (P7-D15) after being told that copies kept elsewhere are outside Zamor.
 */
export function RecordDetailScreen({ id }: { id: string }) {
  const router = useRouter();
  const hydrated = useHydrated();
  const athlete = useOptionalAthlete();
  const record = useRecord(id);
  const versions = useRecordVersions(id);
  const capabilities = useRecordCapabilities();
  const [confirming, setConfirming] = useState<Confirming>(null);
  const [sharing, setSharing] = useState(false);
  const [revising, setRevising] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const approve = useMutation(approveRecord, ACTION_ERROR, describeActionError);
  const archive = useMutation(archiveRecord, ACTION_ERROR, describeActionError);
  const removeDraft = useMutation(deleteRecordDraft, ACTION_ERROR, describeActionError);
  const removeAll = useMutation(deleteRecordLineage, ACTION_ERROR, describeActionError);

  if (record.loading) return <Spinner label="Fetching the record" />;
  const current = record.data;
  const isSubject = current !== null && athlete !== null && current.athlete_id === athlete.id;
  const backHref = current && !isSubject ? `/shared/${current.athlete_id}?tab=timeline` : "/records";
  const backLabel = current && !isSubject ? current.athlete_display_name : MY_RECORD_TITLE;

  if (record.error) {
    return (
      <div className="flex flex-col gap-3">
        <BackLink href="/records">{MY_RECORD_TITLE}</BackLink>
        <ErrorMessage>{record.error}</ErrorMessage>
      </div>
    );
  }
  if (!current) {
    return (
      <div className="flex flex-col gap-4" data-testid="record-not-found">
        <BackLink href="/records">{MY_RECORD_TITLE}</BackLink>
        <PageTitle>{RECORD_NOT_FOUND_TITLE}</PageTitle>
        <EmptyState title={RECORD_NOT_FOUND_TITLE} description={RECORD_NOT_FOUND_TEXT} />
      </div>
    );
  }

  const clinicalEnabled = capabilities.data?.clinical_notes_enabled ?? false;
  const gatedOff = GATED_TYPES.has(current.record_type) && !clinicalEnabled;
  const isDraft = current.status === "draft";
  const canApprove = current.is_author && isDraft && !gatedOff;
  const canRevise = current.is_author && current.is_latest && (isDraft || current.status === "approved") && !gatedOff;
  const canArchive = current.is_author && current.status === "approved";
  const canDeleteDraft = current.is_author && isDraft;
  const canDeleteAll = isSubject && current.approved_at !== null;
  const error = approve.error ?? archive.error ?? removeDraft.error ?? removeAll.error;

  function refresh(message: string) {
    setNotice(message);
    record.reload();
    versions.reload();
  }

  return (
    <div className="flex flex-col gap-4">
      <BackLink href={backHref}>{backLabel}</BackLink>
      <PageTitle eyebrow={current.athlete_display_name}>{recordTypeLabel(current.record_type)}</PageTitle>
      {notice ? <StatusNote testId="record-notice">{notice}</StatusNote> : null}
      <article className="flex flex-col gap-3 rounded-card bg-surface p-4 shadow-card" aria-label={recordTypeLabel(current.record_type)} data-testid="record-detail">
        <p className="flex flex-wrap gap-x-2 text-xs text-muted">
          <span data-testid="record-status">{recordStatusLabel(current.status)}</span>
          <span>· {versionLine(current.version)}</span>
          {hydrated ? <span>· {formatInstantDate(current.event_at)}</span> : null}
        </p>
        <p className="text-xs text-muted">{byLine(current.author_display_name, current.team_name)}</p>
        {isDraft ? <p className="text-xs font-semibold">{DRAFT_NOTE}</p> : null}
        <RecordBody record={current} />
        <p className="text-xs text-muted" data-testid="record-provenance">
          {WRITTEN_BY_PERSON} {SOURCE_LABELS[current.source]}.
        </p>
        {current.approved_at && hydrated ? <p className="text-xs text-muted">{approvedLine(current.approved_by_display_name, formatInstantDate(current.approved_at))}</p> : null}
      </article>

      {error ? <ErrorMessage>{error}</ErrorMessage> : null}

      {revising ? (
        <RecordEditor
          athleteId={current.athlete_id}
          subjectAthleteId={current.athlete_id}
          types={[current.record_type]}
          scopes={[{ teamId: current.team_id, label: current.team_name ?? "" }]}
          today={hydrated ? todayIso() : current.event_at.slice(0, 10)}
          revising={current}
          onCancel={() => setRevising(false)}
          onSaved={(saved) => {
            setRevising(false);
            setNotice(DRAFT_SAVED);
            router.push(`/records/${saved.id}`);
          }}
        />
      ) : null}

      {confirming === "archive" ? (
        <InlineConfirm
          question={ARCHIVE_QUESTION}
          confirmLabel={ARCHIVE_LABEL}
          cancelLabel={KEEP_LABEL}
          busy={archive.busy}
          onCancel={() => setConfirming(null)}
          onConfirm={() => {
            void archive.run(current.id).then((result) => {
              setConfirming(null);
              if (result) refresh(ARCHIVED_MESSAGE);
            });
          }}
        />
      ) : null}
      {confirming === "delete-draft" ? (
        <InlineConfirm
          question={DELETE_DRAFT_QUESTION}
          confirmLabel={DELETE_DRAFT_LABEL}
          cancelLabel={KEEP_LABEL}
          busy={removeDraft.busy}
          onCancel={() => setConfirming(null)}
          onConfirm={() => {
            // `run` resolves null when the request failed: stay here so the error is shown.
            void removeDraft.run(current.id).then((result) => {
              if (result === null) return;
              setConfirming(null);
              router.push(backHref);
            });
          }}
        />
      ) : null}
      {confirming === "delete-all" ? (
        <div className="flex flex-col gap-2" data-testid="delete-all-confirm">
          {current.record_type === "restriction_summary" ? (
            <p className="text-sm text-muted" data-testid="summary-delete-note">
              {SUMMARY_DELETE_NOTE}
            </p>
          ) : null}
          <p className="text-sm text-muted" data-testid="outside-copies-note">
            {OUTSIDE_COPIES_NOTE}
          </p>
          <InlineConfirm
            question={DELETE_RECORD_QUESTION}
            confirmLabel={DELETE_RECORD_LABEL}
            cancelLabel={KEEP_LABEL}
            busy={removeAll.busy}
            onCancel={() => setConfirming(null)}
            onConfirm={() => {
              // A failed delete must not look done: the record is still there for everyone.
              void removeAll.run(current.id).then((result) => {
                if (result === null) return;
                setConfirming(null);
                router.push("/records");
              });
            }}
          />
        </div>
      ) : null}

      {!revising && confirming === null ? (
        <div className="flex flex-wrap gap-2" data-testid="record-actions">
          {canApprove ? (
            <Button
              loading={approve.busy}
              onClick={() => {
                if (current.record_type === "restriction_summary") {
                  setSharing(true);
                  return;
                }
                void approve.run(current.id, { version: current.version }).then((result) => {
                  if (result) refresh(APPROVED_MESSAGE);
                });
              }}
            >
              {APPROVE_LABEL}
            </Button>
          ) : null}
          {canRevise ? (
            <Button variant="secondary" onClick={() => setRevising(true)}>
              {REVISE_LABEL}
            </Button>
          ) : null}
          {canArchive ? (
            <Button variant="secondary" onClick={() => setConfirming("archive")}>
              {ARCHIVE_LABEL}
            </Button>
          ) : null}
          {canDeleteDraft ? (
            <Button variant="secondary" onClick={() => setConfirming("delete-draft")}>
              {DELETE_DRAFT_LABEL}
            </Button>
          ) : null}
          {canDeleteAll ? (
            <Button variant="secondary" onClick={() => setConfirming("delete-all")}>
              {DELETE_RECORD_LABEL}
            </Button>
          ) : null}
        </div>
      ) : null}

      {current.record_type === "restriction_summary" && canApprove ? (
        <ShareDialog
          record={current}
          open={sharing}
          onClose={() => setSharing(false)}
          onApproved={() => {
            setSharing(false);
            refresh(APPROVED_MESSAGE);
          }}
        />
      ) : null}

      <section aria-labelledby="versions-heading" className="flex flex-col gap-2">
        <h2 id="versions-heading" className="text-lg font-bold">
          {VERSIONS_HEADING}
        </h2>
        <p className="text-sm text-muted">{VERSIONS_NOTE}</p>
        {versions.error ? <ErrorMessage>{versions.error}</ErrorMessage> : null}
        {versions.data ? (
          <ol className="flex flex-col gap-2" aria-label={VERSIONS_HEADING}>
            {versions.data.items.map((version) => (
              <li key={version.id} className="flex flex-col gap-1 rounded-card bg-surface p-3 shadow-card" data-testid="record-version">
                <span className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
                  <span className="font-semibold">{versionLine(version.version)}</span>
                  <span className="text-xs text-muted">
                    {recordStatusLabel(version.status)}
                    {version.is_latest ? ` · ${LATEST_BADGE}` : ""}
                  </span>
                </span>
                <RecordBody record={version} />
              </li>
            ))}
          </ol>
        ) : null}
      </section>
    </div>
  );
}
