"use client";

import { useState } from "react";
import { Button, Card, ErrorMessage, Input, Select, Spinner, TextArea } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { createEquipment, createEquipmentEvent, deleteEquipment, patchEquipment } from "@/lib/api/endpoints";
import type { EquipmentEventKind, EquipmentKind, EquipmentOut } from "@/lib/api/types";
import {
  EQUIPMENT_EVENT_KIND_LABELS,
  EQUIPMENT_KIND_HEADINGS,
  EQUIPMENT_KIND_OPTIONS,
  TENSION_UNIT_OPTIONS,
} from "@/lib/labels";
import { hasErrors } from "@/lib/session/activityForm";
import {
  ADD_EQUIPMENT_LABEL,
  ADD_EVENT_LABEL,
  DELETE_EQUIPMENT_LABEL,
  EQUIPMENT_DELETE_ERROR,
  EQUIPMENT_EVENT_ERROR,
  EQUIPMENT_HEADING,
  EQUIPMENT_KIND_LABEL,
  EQUIPMENT_MODEL_LABEL,
  EQUIPMENT_NAME_LABEL,
  EQUIPMENT_NOTE,
  EQUIPMENT_SAVE_ERROR,
  EQUIPMENT_SIZE_LABEL,
  EQUIPMENT_STARTED_LABEL,
  EQUIPMENT_STRING_LABEL,
  EQUIPMENT_TENSION_LABEL,
  EQUIPMENT_TENSION_UNIT_LABEL,
  EVENT_DATE_LABEL,
  EVENT_KIND_LABEL,
  EVENT_NOTE_LABEL,
  NO_EQUIPMENT_MESSAGE,
  RETIRE_LABEL,
  SAVE_EQUIPMENT_LABEL,
  SAVE_EVENT_LABEL,
} from "@/lib/tennis/copy";
import { describeDetails, describeUsage } from "@/lib/tennis/equipment";
import {
  DETAIL_FIELDS,
  EQUIPMENT_SIZE_MAX,
  EQUIPMENT_TEXT_MAX,
  EVENT_NOTE_MAX,
  emptyEquipmentForm,
  emptyEventForm,
  formToEquipmentIn,
  formToEventIn,
  validateEquipmentForm,
  validateEventForm,
  type EquipmentForm,
  type EquipmentFormErrors,
  type EventForm,
  type EventFormErrors,
} from "@/lib/tennis/equipmentForm";
import { useEquipment } from "@/lib/tennis/hooks";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

const KIND_ORDER: readonly EquipmentKind[] = ["racket", "strings", "shoes"];

/** "Retired" is recorded by the Retire button, so the date form offers the other three. */
const EVENT_OPTIONS = (["restrung", "replaced", "started_using"] as const).map((kind) => ({
  value: kind,
  label: EQUIPMENT_EVENT_KIND_LABELS[kind],
}));

function errorText(error: unknown, fallback: string): string {
  return isApiError(error) ? error.message : fallback;
}

function EquipmentFormCard({
  today,
  onSaved,
  onCancel,
}: {
  today: string;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [form, setForm] = useState<EquipmentForm>(() => emptyEquipmentForm());
  const [errors, setErrors] = useState<EquipmentFormErrors>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fields = DETAIL_FIELDS[form.kind];
  const set = (patch: Partial<EquipmentForm>) => setForm((current) => ({ ...current, ...patch }));

  async function save() {
    const next = validateEquipmentForm(form, today);
    setErrors(next);
    if (hasErrors(next)) return;
    setSaving(true);
    setError(null);
    try {
      const created = await createEquipment(formToEquipmentIn(form));
      if (form.started_on !== "") {
        await createEquipmentEvent(created.id, { kind: "started_using", date: form.started_on, note: null });
      }
    } catch (cause) {
      setSaving(false);
      if (redirectIfUnauthorized(cause)) return;
      setError(errorText(cause, EQUIPMENT_SAVE_ERROR));
      return;
    }
    setSaving(false);
    onSaved();
  }

  return (
    <Card className="flex flex-col gap-3">
      <h3 className="text-base font-bold">{ADD_EQUIPMENT_LABEL}</h3>
      <Select
        id="new-equipment-kind"
        name="kind"
        label={EQUIPMENT_KIND_LABEL}
        options={EQUIPMENT_KIND_OPTIONS}
        value={form.kind}
        disabled={saving}
        onChange={(event) => set({ kind: event.target.value as EquipmentKind })}
      />
      <Input
        id="new-equipment-name"
        name="equipment_name"
        label={EQUIPMENT_NAME_LABEL}
        autoComplete="off"
        maxLength={EQUIPMENT_TEXT_MAX}
        value={form.name}
        disabled={saving}
        onChange={(event) => set({ name: event.target.value })}
        error={errors.name}
      />
      {fields.includes("model") ? (
        <Input id="new-equipment-model" name="model" label={EQUIPMENT_MODEL_LABEL} optional autoComplete="off" maxLength={EQUIPMENT_TEXT_MAX} value={form.model} disabled={saving} onChange={(event) => set({ model: event.target.value })} error={errors.model} />
      ) : null}
      {fields.includes("string_type") ? (
        <Input id="new-equipment-string" name="string_type" label={EQUIPMENT_STRING_LABEL} optional autoComplete="off" maxLength={EQUIPMENT_TEXT_MAX} value={form.string_type} disabled={saving} onChange={(event) => set({ string_type: event.target.value })} error={errors.string_type} />
      ) : null}
      {fields.includes("tension") ? (
        <div className="grid grid-cols-[1fr_auto] gap-3">
          <Input id="new-equipment-tension" name="tension" label={EQUIPMENT_TENSION_LABEL} optional type="number" inputMode="decimal" min={0} max={90} step="any" value={form.tension} disabled={saving} onChange={(event) => set({ tension: event.target.value })} error={errors.tension} />
          <Select id="new-equipment-tension-unit" name="tension_unit" label={EQUIPMENT_TENSION_UNIT_LABEL} options={TENSION_UNIT_OPTIONS} value={form.tension_unit} disabled={saving} onChange={(event) => set({ tension_unit: event.target.value as EquipmentForm["tension_unit"] })} />
        </div>
      ) : null}
      {fields.includes("size") ? (
        <Input id="new-equipment-size" name="size" label={EQUIPMENT_SIZE_LABEL} optional autoComplete="off" maxLength={EQUIPMENT_SIZE_MAX} value={form.size} disabled={saving} onChange={(event) => set({ size: event.target.value })} error={errors.size} />
      ) : null}
      <Input
        id="new-equipment-started"
        name="started_on"
        label={EQUIPMENT_STARTED_LABEL}
        optional
        type="date"
        max={today}
        value={form.started_on}
        disabled={saving}
        onChange={(event) => set({ started_on: event.target.value })}
        error={errors.started_on}
      />
      {error ? <ErrorMessage>{error}</ErrorMessage> : null}
      <div className="flex gap-2">
        <Button variant="secondary" disabled={saving} onClick={onCancel}>
          Cancel
        </Button>
        <Button className="flex-1" loading={saving} onClick={() => void save()}>
          {SAVE_EQUIPMENT_LABEL}
        </Button>
      </div>
    </Card>
  );
}

type Mode = { kind: "event"; form: EventForm; errors: EventFormErrors } | { kind: "retire" } | { kind: "delete" } | null;

function EquipmentRow({ item, today, onChanged }: { item: EquipmentOut; today: string; onChanged: () => void }) {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [mode, setMode] = useState<Mode>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const details = describeDetails(item.details);
  const idPrefix = `equipment-${item.id}`;

  async function run(action: () => Promise<unknown>, fallback: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (cause) {
      setBusy(false);
      if (redirectIfUnauthorized(cause)) return;
      setError(errorText(cause, fallback));
      return;
    }
    setBusy(false);
    setMode(null);
    onChanged();
  }

  function saveEvent() {
    if (mode?.kind !== "event") return;
    const errors = validateEventForm(mode.form, today);
    if (hasErrors(errors)) {
      setMode({ ...mode, errors });
      return;
    }
    void run(() => createEquipmentEvent(item.id, formToEventIn(mode.form)), EQUIPMENT_EVENT_ERROR);
  }

  return (
    <Card as="li" className="flex flex-col gap-2" data-testid="equipment-row">
      <div className="flex flex-col gap-0.5">
        <p className="font-semibold">{item.name}</p>
        {details ? <p className="text-sm text-muted">{details}</p> : null}
        <p className="text-sm font-medium" data-testid="equipment-usage">
          {describeUsage(item)}
        </p>
      </div>

      {mode?.kind === "event" ? (
        <div className="flex flex-col gap-3 rounded-chip border border-border p-3">
          <Select
            id={`${idPrefix}-event-kind`}
            name="event_kind"
            label={EVENT_KIND_LABEL}
            options={EVENT_OPTIONS}
            value={mode.form.kind}
            disabled={busy}
            onChange={(event) => setMode({ ...mode, form: { ...mode.form, kind: event.target.value as EquipmentEventKind } })}
          />
          <Input
            id={`${idPrefix}-event-date`}
            name="event_date"
            label={EVENT_DATE_LABEL}
            type="date"
            max={today}
            value={mode.form.date}
            disabled={busy}
            onChange={(event) => setMode({ ...mode, form: { ...mode.form, date: event.target.value } })}
            error={mode.errors.date}
          />
          <TextArea
            id={`${idPrefix}-event-note`}
            name="event_note"
            label={EVENT_NOTE_LABEL}
            optional
            rows={2}
            maxLength={EVENT_NOTE_MAX}
            value={mode.form.note}
            disabled={busy}
            onChange={(event) => setMode({ ...mode, form: { ...mode.form, note: event.target.value } })}
            error={mode.errors.note}
          />
          <div className="flex gap-2">
            <Button variant="secondary" disabled={busy} onClick={() => setMode(null)}>
              Cancel
            </Button>
            <Button className="flex-1" loading={busy} onClick={saveEvent}>
              {SAVE_EVENT_LABEL}
            </Button>
          </div>
        </div>
      ) : null}

      {mode?.kind === "retire" ? (
        <div className="flex flex-col gap-2">
          <p className="text-sm">Retire {item.name}? It stays in your list as not in use.</p>
          <div className="flex gap-2">
            <Button variant="secondary" disabled={busy} onClick={() => setMode(null)}>
              Keep using it
            </Button>
            <Button
              variant="secondary"
              loading={busy}
              onClick={() =>
                void run(async () => {
                  await createEquipmentEvent(item.id, { kind: "retired", date: today, note: null });
                  await patchEquipment(item.id, { active: false });
                }, EQUIPMENT_SAVE_ERROR)
              }
            >
              Yes, retire
            </Button>
          </div>
        </div>
      ) : null}

      {mode?.kind === "delete" ? (
        <div className="flex flex-col gap-2">
          <p className="text-sm">Delete {item.name} and its dates? This can&rsquo;t be undone.</p>
          <div className="flex gap-2">
            <Button variant="secondary" disabled={busy} onClick={() => setMode(null)}>
              Keep it
            </Button>
            <Button variant="secondary" className="text-error" loading={busy} onClick={() => void run(() => deleteEquipment(item.id), EQUIPMENT_DELETE_ERROR)}>
              Yes, delete
            </Button>
          </div>
        </div>
      ) : null}

      {mode === null ? (
        <div className="flex flex-wrap gap-1">
          {item.active ? (
            <>
              <Button variant="ghost" className="px-2 text-sm" aria-label={`${ADD_EVENT_LABEL} for ${item.name}`} onClick={() => setMode({ kind: "event", form: emptyEventForm(today), errors: {} })}>
                {ADD_EVENT_LABEL}
              </Button>
              <Button variant="ghost" className="px-2 text-sm" aria-label={`${RETIRE_LABEL} ${item.name}`} onClick={() => setMode({ kind: "retire" })}>
                {RETIRE_LABEL}
              </Button>
            </>
          ) : null}
          <Button variant="ghost" className="px-2 text-sm" aria-label={`${DELETE_EQUIPMENT_LABEL} ${item.name}`} onClick={() => setMode({ kind: "delete" })}>
            {DELETE_EQUIPMENT_LABEL}
          </Button>
        </div>
      ) : null}
      {error ? <ErrorMessage>{error}</ErrorMessage> : null}
    </Card>
  );
}

/**
 * Equipment on /you (docs/API.md "Equipment"; display only, no reminders): items grouped by
 * kind with "Restrung 12 hours of tennis ago" style lines, "Add equipment", "Add a date"
 * (restrung, replaced, started using), "Retire" and "Delete". No wear or body wording.
 */
export function EquipmentSection({ today }: { today: string | null }) {
  const equipment = useEquipment();
  const [adding, setAdding] = useState(false);
  const items = equipment.data?.items ?? [];

  return (
    <section aria-labelledby="equipment-heading" className="flex flex-col gap-3">
      <h2 id="equipment-heading" className="text-lg font-bold">
        {EQUIPMENT_HEADING}
      </h2>
      <p className="text-sm text-muted">{EQUIPMENT_NOTE}</p>
      {equipment.loading ? (
        <div className="flex justify-center py-2">
          <Spinner label="Fetching your equipment" />
        </div>
      ) : null}
      {equipment.error ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{equipment.error}</ErrorMessage>
          <div>
            <Button variant="secondary" onClick={equipment.reload}>
              Try again
            </Button>
          </div>
        </div>
      ) : null}
      {equipment.data && items.length === 0 ? <p className="text-sm text-muted">{NO_EQUIPMENT_MESSAGE}</p> : null}
      {today !== null
        ? KIND_ORDER.map((kind) => {
            const ofKind = items.filter((item) => item.kind === kind);
            if (ofKind.length === 0) return null;
            return (
              <div key={kind} className="flex flex-col gap-2">
                <h3 id={`equipment-${kind}-heading`} className="text-sm font-semibold tracking-wide text-muted uppercase">
                  {EQUIPMENT_KIND_HEADINGS[kind]}
                </h3>
                <ul className="flex flex-col gap-2" aria-labelledby={`equipment-${kind}-heading`}>
                  {ofKind.map((item) => (
                    <EquipmentRow key={item.id} item={item} today={today} onChanged={equipment.reload} />
                  ))}
                </ul>
              </div>
            );
          })
        : null}
      {today !== null ? (
        adding ? (
          <EquipmentFormCard
            today={today}
            onCancel={() => setAdding(false)}
            onSaved={() => {
              setAdding(false);
              equipment.reload();
            }}
          />
        ) : (
          <Button variant="secondary" fullWidth onClick={() => setAdding(true)}>
            {ADD_EQUIPMENT_LABEL}
          </Button>
        )
      ) : null}
    </section>
  );
}
