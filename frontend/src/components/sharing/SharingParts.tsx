"use client";

import { useId, type ReactNode } from "react";
import { useAthleteCapabilities } from "@/components/layout/AthleteProvider";
import { Button } from "@/components/ui";
import type { DataCategory, GrantRole } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import {
  CATEGORY_DESCRIPTIONS,
  DIGEST_HINT,
  DIGEST_LABEL,
  DIGEST_MINOR_NOTE,
  EVERYDAY_CATEGORIES,
  HEALTH_CATEGORIES,
  HEALTH_GROUP_HEADING,
  RECORD_CATEGORIES,
  RECORD_GROUP_HEADING,
  categoryLabel,
  type GrantableCategory,
  type SharableCategory,
} from "@/lib/sharing/copy";
import { orderedCategories, roleMayHold, toggleCategory } from "@/lib/sharing/grantForm";

/** The shared categories as small static chips (text, never colour alone). */
export function CategoryChips({ categories, label }: { categories: readonly DataCategory[]; label: string }) {
  const known: readonly DataCategory[] = orderedCategories(categories);
  const ordered = [...known, ...categories.filter((category) => !known.includes(category))];
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label={label}>
      {ordered.map((category) => (
        <li key={category} className="rounded-chip bg-primary-soft px-2.5 py-1 text-xs font-semibold text-foreground">
          {categoryLabel(category)}
        </li>
      ))}
    </ul>
  );
}

export type StatusTone = "active" | "waiting" | "ended";

/** A status in words, with a small shape so the tone is never carried by colour alone. */
export function StatusPill({ tone, children, className }: { tone: StatusTone; children: ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold",
        tone === "active" && "bg-primary-soft text-foreground",
        tone === "waiting" && "border border-dashed border-border bg-surface text-foreground",
        tone === "ended" && "bg-surface-muted text-muted",
        className,
      )}
      data-testid="status-pill"
    >
      <span
        aria-hidden="true"
        className={cn(
          "inline-block h-2 w-2",
          tone === "active" && "rounded-full bg-primary",
          tone === "waiting" && "rounded-full border-2 border-muted",
          tone === "ended" && "h-0.5 w-2.5 bg-muted",
        )}
      />
      {children}
    </span>
  );
}

/** "Are you sure?" in place, with the safe choice second and both 44px tall. */
export function InlineConfirm({
  question,
  confirmLabel,
  cancelLabel,
  onConfirm,
  onCancel,
  busy = false,
}: {
  question: string;
  confirmLabel: string;
  cancelLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
  busy?: boolean;
}) {
  return (
    <div role="group" aria-label={question} className="flex flex-col gap-2 rounded-card bg-surface-muted p-3">
      <p className="text-sm">{question}</p>
      <div className="flex flex-wrap gap-2">
        <Button variant="primary" loading={busy} onClick={onConfirm}>
          {confirmLabel}
        </Button>
        <Button variant="secondary" disabled={busy} onClick={onCancel}>
          {cancelLabel}
        </Button>
      </div>
    </div>
  );
}

function CategoryToggle({
  category,
  checked,
  onToggle,
  disabled,
}: {
  category: GrantableCategory;
  checked: boolean;
  onToggle: () => void;
  disabled: boolean;
}) {
  const id = useId();
  return (
    <li>
      <label
        htmlFor={id}
        className={cn(
          "flex min-h-11 cursor-pointer items-start gap-3 rounded-card border px-3 py-2.5",
          checked ? "border-primary bg-primary-soft" : "border-border bg-surface",
        )}
      >
        <input
          id={id}
          type="checkbox"
          checked={checked}
          disabled={disabled}
          onChange={onToggle}
          aria-describedby={`${id}-description`}
          className="mt-0.5 h-5 w-5 shrink-0 accent-[var(--primary)]"
          data-category={category}
        />
        <span className="flex flex-col gap-0.5">
          <span className="text-sm font-semibold">{categoryLabel(category)}</span>
          <span id={`${id}-description`} className="text-xs text-muted">
            {CATEGORY_DESCRIPTIONS[category]}
          </span>
        </span>
      </label>
    </li>
  );
}

/**
 * The everyday categories this athlete can offer: "Matches" only with the `matches` capability
 * (Phase 7, AC7.2), or when it is already on (a grant made while the athlete still played tennis).
 */
export function everydayCategoriesFor(
  capabilities: { matches: boolean },
  value: readonly GrantableCategory[],
): readonly SharableCategory[] {
  return EVERYDAY_CATEGORIES.filter(
    (category) => category !== "matches" || capabilities.matches || value.includes("matches"),
  );
}

/**
 * One opt-in per category, all off until switched on. The health-related ones (wellness,
 * soreness and pain) sit in their own visibly separate group: never bundled, never implied.
 */
export function CategoryToggles({
  legend,
  hint,
  value,
  onChange,
  error,
  disabled = false,
  role,
  recordCategories = false,
}: {
  legend: string;
  hint?: string;
  value: readonly GrantableCategory[];
  onChange: (next: GrantableCategory[]) => void;
  error?: string;
  disabled?: boolean;
  /** Phase 7b: offer only what this grant role may hold (`ROLES_FOR_CATEGORY`); already-on ones stay. */
  role?: GrantRole;
  /** Phase 7b: offer the staff-written record categories (adults only). */
  recordCategories?: boolean;
}) {
  const hintId = useId();
  const errorId = useId();
  const capabilities = useAthleteCapabilities();
  const allowed = (category: GrantableCategory) => role === undefined || roleMayHold(role, category) || value.includes(category);
  const everyday = everydayCategoriesFor(capabilities, value).filter(allowed);
  const health = HEALTH_CATEGORIES.filter(allowed);
  const records = recordCategories ? RECORD_CATEGORIES.filter(allowed) : RECORD_CATEGORIES.filter((category) => value.includes(category));
  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(" ") || undefined;
  return (
    <fieldset className="flex flex-col gap-2" aria-describedby={describedBy}>
      <legend className="text-sm font-medium">{legend}</legend>
      {hint ? (
        <p id={hintId} className="text-sm text-muted">
          {hint}
        </p>
      ) : null}
      <ul className="flex flex-col gap-2">
        {everyday.map((category) => (
          <CategoryToggle
            key={category}
            category={category}
            checked={value.includes(category)}
            disabled={disabled}
            onToggle={() => onChange(toggleCategory(value, category))}
          />
        ))}
      </ul>
      <div className="flex flex-col gap-2 rounded-card border border-dashed border-border p-3" role="group" aria-labelledby={`${hintId}-health`}>
        <p id={`${hintId}-health`} className="text-sm font-semibold">
          {HEALTH_GROUP_HEADING}
        </p>
        <ul className="flex flex-col gap-2">
          {health.map((category) => (
            <CategoryToggle
              key={category}
              category={category}
              checked={value.includes(category)}
              disabled={disabled}
              onToggle={() => onChange(toggleCategory(value, category))}
            />
          ))}
        </ul>
      </div>
      {records.length > 0 ? (
        <div className="flex flex-col gap-2 rounded-card border border-dashed border-border p-3" role="group" aria-labelledby={`${hintId}-records`}>
          <p id={`${hintId}-records`} className="text-sm font-semibold">
            {RECORD_GROUP_HEADING}
          </p>
          <ul className="flex flex-col gap-2">
            {records.map((category) => (
              <CategoryToggle
                key={category}
                category={category}
                checked={value.includes(category)}
                disabled={disabled}
                onToggle={() => onChange(toggleCategory(value, category))}
              />
            ))}
          </ul>
        </div>
      ) : null}
      {error ? (
        <p id={errorId} className="text-sm text-error">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}

/**
 * "Include me in their weekly overview" (the grant's `digest` option): off unless switched on.
 * It matters for every athlete: the overview lists only athletes whose grant has Load and this
 * option. Under 18 the hint says the guardian approves it, like every other widening.
 */
export function DigestToggle({
  checked,
  onChange,
  isMinor,
  disabled = false,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  isMinor: boolean;
  disabled?: boolean;
}) {
  const id = useId();
  return (
    <label
      htmlFor={id}
      className={cn(
        "flex min-h-11 cursor-pointer items-start gap-3 rounded-card border px-3 py-2.5",
        checked ? "border-primary bg-primary-soft" : "border-border bg-surface",
      )}
    >
      <input
        id={id}
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
        aria-labelledby={`${id}-label`}
        aria-describedby={`${id}-description`}
        className="mt-0.5 h-5 w-5 shrink-0 accent-[var(--primary)]"
        data-testid="digest-toggle"
      />
      <span className="flex flex-col gap-0.5">
        <span id={`${id}-label`} className="text-sm font-semibold">
          {DIGEST_LABEL}
        </span>
        <span id={`${id}-description`} className="text-xs text-muted">
          {DIGEST_HINT}
          {isMinor ? ` ${DIGEST_MINOR_NOTE}` : ""}
        </span>
      </span>
    </label>
  );
}
