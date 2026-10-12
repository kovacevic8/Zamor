"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { SHARING_LINK_CLASS } from "@/components/sharing/SharingScreen";
import { Button, ErrorMessage, Spinner } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { disconnectConnection, startConnection, syncConnection } from "@/lib/api/endpoints";
import type { ConnectionOut, ImportCounts, Provider } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDateTime } from "@/lib/format";
import { dayOf } from "@/lib/integrations/format";
import { callbackNotice, hasCallbackQuery, type CallbackNotice } from "@/lib/integrations/callback";
import {
  CONFIRM_DISCONNECT,
  CONNECTED_APPS_HEADING,
  CONNECTED_APPS_INTRO,
  CONNECTIONS_LOADING,
  CONNECT_ACTION,
  CONSENT_CANCEL,
  CONSENT_LAST_30_DAYS,
  CONSENT_MINOR_LINE,
  CONSENT_NOT_COUNTED,
  DELETE_DATA_HINT,
  DISCONNECT_ACTION,
  DISCONNECT_CHOICE_LEGEND,
  DISMISS,
  KEEP_DATA_OPTION,
  NOT_AVAILABLE,
  NOT_AVAILABLE_TEXT,
  NOT_UPDATED_YET,
  PROVIDER_NAMES,
  PROVIDER_READS,
  RECONNECT_ACTION,
  STATUS_LABELS,
  SYNC_ACTION,
  TRY_AGAIN,
  connectedOn,
  connectionProblem,
  consentHeading,
  continueTo,
  deleteDataOption,
  disconnectError,
  disconnectHeading,
  disconnectText,
  disconnected,
  lastUpdated,
  redirectingTo,
  reviewWorkoutsLink,
  startError,
  syncDone,
  syncError,
  syncingStatus,
} from "@/lib/integrations/copy";
import { useConnections } from "@/lib/integrations/hooks";
import { cleanCallbackQuery, goToProvider } from "@/lib/integrations/navigate";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

const PILL = "inline-flex items-center rounded-full border border-border bg-surface px-2 py-0.5 text-xs font-semibold";

type Panel = "consent" | "disconnect" | null;
type Result = { kind: "status"; text: string; counts?: ImportCounts } | { kind: "error"; text: string } | null;

/**
 * "Connected apps" (integrations, docs/INTEGRATIONS.md, AC I-5): one card per provider with its
 * status, connected date and last update, problems in plain words, and Connect (behind a short
 * consent step) / Sync now / Disconnect (with the keep-or-delete choice). Also shows the message
 * for the OAuth callback's return query, then removes that query from the address bar.
 */
export function ConnectedApps() {
  const connections = useConnections();
  const [notice, setNotice] = useState<CallbackNotice | null>(null);
  const noticeRef = useRef<HTMLDivElement>(null);
  const providers = connections.data?.providers ?? [];

  useEffect(() => {
    const search = window.location.search;
    if (!hasCallbackQuery(search)) return;
    // Read once on arrival from the provider, then drop the query so a reload does not repeat it.
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the query is only readable after mount
    setNotice(callbackNotice(search));
    cleanCallbackQuery();
  }, []);

  useEffect(() => {
    if (notice) noticeRef.current?.focus();
  }, [notice]);

  return (
    <section aria-labelledby="connected-apps-heading" className="flex flex-col gap-3">
      <h2 id="connected-apps-heading" className="text-lg font-bold">
        {CONNECTED_APPS_HEADING}
      </h2>
      <p className="text-sm text-muted">{CONNECTED_APPS_INTRO}</p>

      <div ref={noticeRef} tabIndex={-1} data-testid="connection-notice" className="flex flex-col outline-none focus-visible:outline-2">
        <div
          role="status"
          aria-live="polite"
          className={notice?.kind === "success" ? "flex items-start justify-between gap-2 rounded-card bg-primary-soft p-4 text-sm font-medium" : "sr-only"}
        >
          {notice?.kind === "success" ? (
            <>
              <p>{notice.text}</p>
              <Button variant="secondary" className="shrink-0" onClick={() => setNotice(null)}>
                {DISMISS}
              </Button>
            </>
          ) : null}
        </div>
        {notice?.kind === "error" ? (
          <div role="alert" className="flex items-start justify-between gap-2 rounded-card border border-error bg-error-soft p-4 text-sm font-medium">
            <p>{notice.text}</p>
            <Button variant="secondary" className="shrink-0" onClick={() => setNotice(null)}>
              {DISMISS}
            </Button>
          </div>
        ) : null}
      </div>

      {connections.loading && providers.length === 0 ? (
        <div className="flex justify-center py-4">
          <Spinner label={CONNECTIONS_LOADING} />
        </div>
      ) : null}
      {connections.error ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{connections.error}</ErrorMessage>
          <div>
            <Button variant="secondary" onClick={connections.reload}>
              {TRY_AGAIN}
            </Button>
          </div>
        </div>
      ) : null}

      {providers.length > 0 ? (
        <ul className="flex flex-col gap-3" aria-label={CONNECTED_APPS_HEADING}>
          {providers.map((connection) => (
            <ProviderCard key={connection.provider} connection={connection} onChanged={connections.reload} />
          ))}
        </ul>
      ) : null}
    </section>
  );
}

type ProviderCardProps = {
  connection: ConnectionOut;
  /** Re-reads `GET /connections` after a sync or disconnect. */
  onChanged: () => void;
};

function ProviderCard({ connection, onChanged }: ProviderCardProps) {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const provider: Provider = connection.provider;
  const name = PROVIDER_NAMES[provider];
  const headingId = useId();
  const panelHeadingId = useId();
  const radioName = useId();
  const panelHeading = useRef<HTMLHeadingElement>(null);
  const [panel, setPanel] = useState<Panel>(null);
  const [deleteData, setDeleteData] = useState(false);
  const [busy, setBusy] = useState<"start" | "sync" | "disconnect" | null>(null);
  const [result, setResult] = useState<Result>(null);
  const [panelError, setPanelError] = useState<string | null>(null);

  const { enabled, status } = connection;
  const connected = status === "active";
  const needsReconnect = status === "error" || status === "revoked";
  const problem = enabled ? connectionProblem(name, status, connection.last_error_code, provider) : null;

  useEffect(() => {
    if (panel !== null) panelHeading.current?.focus();
  }, [panel]);

  function open(next: Panel) {
    setPanel(next);
    setDeleteData(false);
    setPanelError(null);
    if (next !== null) setResult(null);
  }

  async function handleContinue() {
    setBusy("start");
    setPanelError(null);
    try {
      const { authorize_url } = await startConnection(provider);
      setResult({ kind: "status", text: redirectingTo(name) });
      goToProvider(authorize_url);
    } catch (error) {
      setBusy(null);
      if (redirectIfUnauthorized(error)) return;
      setPanelError(isApiError(error) ? startError(name, error.status, error.code, error.retryAfter) : startError(name, 0, "", undefined));
    }
  }

  async function handleSync() {
    setBusy("sync");
    setResult({ kind: "status", text: syncingStatus(name) });
    try {
      const response = await syncConnection(provider);
      setResult({ kind: "status", text: syncDone(name, response.counts, provider), counts: response.counts });
      onChanged();
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      setResult({ kind: "error", text: isApiError(error) ? syncError(name, error.status, error.code, error.retryAfter) : syncError(name, 0, "", undefined) });
      if (isApiError(error) && error.code === "reconnect_required") onChanged();
    } finally {
      setBusy(null);
    }
  }

  async function handleDisconnect() {
    setBusy("disconnect");
    setPanelError(null);
    try {
      await disconnectConnection(provider, deleteData);
      setPanel(null);
      setResult({ kind: "status", text: disconnected(name, deleteData) });
      onChanged();
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      setPanelError(disconnectError(name));
    } finally {
      setBusy(null);
    }
  }

  const statusText = enabled ? STATUS_LABELS[status] : NOT_AVAILABLE;
  const newWorkouts = result?.kind === "status" ? (result.counts?.workouts_new ?? 0) : 0;

  return (
    <li
      aria-labelledby={headingId}
      className="flex flex-col gap-3 rounded-card bg-surface p-4 shadow-card"
      data-testid={`provider-${provider}`}
      data-status={enabled ? status : "unavailable"}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id={headingId} className="text-base font-bold">
          {name}
        </h3>
        <span className={cn(PILL, connected ? "text-foreground" : "text-muted")} data-testid="provider-status">
          {statusText}
        </span>
      </div>

      {enabled && (connected || needsReconnect) ? (
        <ul className="flex flex-col gap-0.5 text-sm text-muted" data-testid="provider-dates">
          {connection.connected_at ? <li>{connectedOn(dayOf(connection.connected_at))}</li> : null}
          <li>{connection.last_sync_at ? lastUpdated(formatDateTime(connection.last_sync_at)) : NOT_UPDATED_YET}</li>
        </ul>
      ) : null}

      {problem ? (
        <p className="rounded-card border border-dashed border-border p-3 text-sm font-medium" data-testid="provider-problem">
          {problem}
        </p>
      ) : null}

      <p className="text-sm">{PROVIDER_READS[provider]}</p>
      {!enabled ? <p className="text-sm text-muted">{NOT_AVAILABLE_TEXT}</p> : null}

      {enabled && panel === null ? (
        <div className="flex flex-wrap gap-2">
          {status === "not_connected" || needsReconnect ? (
            <Button onClick={() => open("consent")}>
              {needsReconnect ? RECONNECT_ACTION : CONNECT_ACTION}
              {" "}<span className="sr-only">{name}</span>
            </Button>
          ) : null}
          {connected ? (
            <Button loading={busy === "sync"} disabled={busy !== null} onClick={() => void handleSync()}>
              {SYNC_ACTION}
              {" "}<span className="sr-only">{name}</span>
            </Button>
          ) : null}
          {connected || needsReconnect ? (
            <Button variant="secondary" disabled={busy !== null} onClick={() => open("disconnect")}>
              {DISCONNECT_ACTION}
              {" "}<span className="sr-only">{name}</span>
            </Button>
          ) : null}
        </div>
      ) : null}

      {panel === "consent" ? (
        <div role="group" aria-labelledby={panelHeadingId} className="flex flex-col gap-3 border-t border-border pt-3" data-testid="consent-step">
          <h4 id={panelHeadingId} ref={panelHeading} tabIndex={-1} className="text-base font-semibold">
            {consentHeading(name)}
          </h4>
          <ul className="flex list-disc flex-col gap-1 pl-5 text-sm">
            <li>{PROVIDER_READS[provider]}</li>
            <li>{CONSENT_NOT_COUNTED}</li>
            <li>{CONSENT_LAST_30_DAYS}</li>
          </ul>
          <p className="text-sm font-medium">{CONSENT_MINOR_LINE}</p>
          <div className="flex flex-wrap gap-2">
            <Button loading={busy === "start"} onClick={() => void handleContinue()}>
              {continueTo(name)}
            </Button>
            <Button variant="secondary" disabled={busy === "start"} onClick={() => open(null)}>
              {CONSENT_CANCEL}
            </Button>
          </div>
          {panelError ? <ErrorMessage>{panelError}</ErrorMessage> : null}
        </div>
      ) : null}

      {panel === "disconnect" ? (
        <div role="group" aria-labelledby={panelHeadingId} className="flex flex-col gap-3 border-t border-border pt-3" data-testid="disconnect-step">
          <h4 id={panelHeadingId} ref={panelHeading} tabIndex={-1} className="text-base font-semibold">
            {disconnectHeading(name)}
          </h4>
          <p className="text-sm">{disconnectText(name)}</p>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-semibold">{DISCONNECT_CHOICE_LEGEND}</legend>
            {[
              { value: false, label: KEEP_DATA_OPTION, hint: null },
              { value: true, label: deleteDataOption(name), hint: DELETE_DATA_HINT },
            ].map((option) => {
              const id = `${radioName}-${option.value ? "delete" : "keep"}`;
              const checked = deleteData === option.value;
              return (
                <label
                  key={id}
                  htmlFor={id}
                  className={cn(
                    "flex min-h-11 cursor-pointer items-start gap-3 rounded-card border px-3 py-2",
                    checked ? "border-primary bg-primary-soft" : "border-border bg-surface",
                  )}
                >
                  <input
                    id={id}
                    type="radio"
                    name={radioName}
                    checked={checked}
                    onChange={() => setDeleteData(option.value)}
                    className="mt-0.5 h-5 w-5 shrink-0 accent-[var(--primary)]"
                  />
                  <span className="flex flex-col text-sm">
                    <span className={cn(checked && "font-semibold")}>{option.label}</span>
                    {option.hint ? <span className="text-muted">{option.hint}</span> : null}
                  </span>
                </label>
              );
            })}
          </fieldset>
          <div className="flex flex-wrap gap-2">
            <Button loading={busy === "disconnect"} onClick={() => void handleDisconnect()}>
              {CONFIRM_DISCONNECT}
              {" "}<span className="sr-only">{name}</span>
            </Button>
            <Button variant="secondary" disabled={busy === "disconnect"} onClick={() => open(null)}>
              {CONSENT_CANCEL}
            </Button>
          </div>
          {panelError ? <ErrorMessage>{panelError}</ErrorMessage> : null}
        </div>
      ) : null}

      <p role="status" aria-live="polite" className={cn("text-sm", result?.kind === "status" ? "" : "sr-only")} data-testid="provider-result">
        {result?.kind === "status" ? result.text : ""}
      </p>
      {result?.kind === "error" ? <ErrorMessage>{result.text}</ErrorMessage> : null}
      {newWorkouts > 0 ? (
        <Link href="/you/connections/workouts" className={SHARING_LINK_CLASS}>
          <span>{reviewWorkoutsLink(newWorkouts)}</span>
          <span aria-hidden="true">›</span>
        </Link>
      ) : null}
    </li>
  );
}
