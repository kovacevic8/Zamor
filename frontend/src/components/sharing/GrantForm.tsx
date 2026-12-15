"use client";

import { useState, type FormEvent } from "react";
import { Button, ChoiceGroup, ErrorMessage, Input, Select } from "@/components/ui";
import { createGrant } from "@/lib/api/endpoints";
import type { GrantOut, GrantRole } from "@/lib/api/types";
import { useMutation } from "@/lib/phase3/hooks";
import {
  CANCEL_LABEL,
  CATEGORIES_HINT,
  CATEGORIES_LABEL,
  FAMILY_NOT_APPLICABLE_MESSAGE,
  ROLE_DESCRIPTIONS,
  END_DATE_HINT,
  END_DATE_LABEL,
  GRANTEE_EMAIL_HINT,
  GRANTEE_EMAIL_LABEL,
  GRANT_FORM_HEADING,
  GRANT_SAVE_ERROR,
  GRANT_EXISTS_MESSAGE,
  GRANT_RATE_LIMITED_MESSAGE,
  OWN_EMAIL_MESSAGE,
  MINOR_APPROVAL_LINE,
  MINOR_GUARDIAN_ROLE_LINE,
  PURPOSE_HINT,
  PURPOSE_LABEL,
  ROLE_LABEL,
  SCOPE_HINT,
  SCOPE_LABEL,
  SCOPE_PERSONAL_OPTION,
  SUBMIT_GRANT_LABEL,
  TEAM_MEMBERSHIP_REQUIRED_MESSAGE,
  roleLabel,
} from "@/lib/sharing/copy";
import { useTeams } from "@/lib/teams/hooks";
import {
  PURPOSE_MAX_LENGTH,
  TEAM_GRANT_ROLES,
  categoriesForRole,
  emptyGrantForm,
  endDateBounds,
  offersDigest,
  roleOptions,
  toGrantCreate,
  validateGrantForm,
  type GrantForm as GrantFormState,
  type GrantFormErrors,
} from "@/lib/sharing/grantForm";
import { CategoryToggles, DigestToggle } from "./SharingParts";
import { EMAIL_NOT_VERIFIED, EmailGateNotice } from "@/components/auth/EmailGateNotice";

type GrantFormProps = {
  today: string;
  isMinor: boolean;
  onCreated: (grant: GrantOut) => void;
  onCancel: () => void;
};

/**
 * "Share with someone": the grantee's account email, the role, each category as its own
 * opt-in (all off), a purpose and an end date (default 3 months, at most 12). The no-pressure
 * line is always shown; under 18 the form says a guardian approves a coach, S&C or physio
 * grant before it starts. Every address gets the same "invitation sent" answer (launch final
 * L3), so nobody learns who has an account; the only email refused is the athlete's own.
 */
export function GrantForm({ today, isMinor, onCreated, onCancel }: GrantFormProps) {
  const [form, setForm] = useState<GrantFormState>(() => emptyGrantForm(today));
  const [errors, setErrors] = useState<GrantFormErrors>({});
  // The guardian-role variant of `grantee_not_eligible` explains the link, so it stays as the API words it.
  const save = useMutation(createGrant, GRANT_SAVE_ERROR, (status, code) => {
    if (code === "grantee_not_eligible" && form.role !== "guardian") return OWN_EMAIL_MESSAGE;
    if (code === "family_not_applicable") return FAMILY_NOT_APPLICABLE_MESSAGE;
    if (status === 409 && code === "grant_exists") return GRANT_EXISTS_MESSAGE;
    if (status === 429) return GRANT_RATE_LIMITED_MESSAGE;
    if (status === 404 && form.teamId) return TEAM_MEMBERSHIP_REQUIRED_MESSAGE;
    return null;
  });
  // Phase 7b: adults may share through a team they are an active member of (never under 18).
  const teams = useTeams(!isMinor);
  const teamOptions = (teams.data?.items ?? []).filter((team) => team.my_status === "active");
  const roleDescription = ROLE_DESCRIPTIONS[form.role];
  const bounds = endDateBounds(today);
  const roles = roleOptions(isMinor)
    .filter((role) => !form.teamId || TEAM_GRANT_ROLES.includes(role))
    .map((role) => ({ value: role, label: roleLabel(role) }));

  function update<K extends keyof GrantFormState>(key: K, value: GrantFormState[K]) {
    setForm((current) => ({ ...current, [key]: value }));
    save.clearError();
  }

  function changeRole(role: GrantRole) {
    setForm((current) => ({ ...current, role, categories: categoriesForRole(current.categories, role) }));
    save.clearError();
  }

  function changeTeam(teamId: string | null) {
    setForm((current) => {
      const role = teamId && !TEAM_GRANT_ROLES.includes(current.role) ? "coach" : current.role;
      return { ...current, teamId, role, categories: categoriesForRole(current.categories, role) };
    });
    save.clearError();
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = validateGrantForm(form, today);
    setErrors(found);
    if (Object.keys(found).length > 0) {
      const first = (["email", "categories", "purpose", "endDate"] as const).find((key) => found[key]);
      if (first === "categories") document.querySelector<HTMLInputElement>("[data-category]")?.focus();
      else if (first) document.getElementById(`grant-${first}`)?.focus();
      return;
    }
    const created = await save.run(toGrantCreate(form, new Date()));
    if (created) onCreated(created);
  }

  return (
    <form
      onSubmit={(event) => void handleSubmit(event)}
      noValidate
      aria-labelledby="grant-form-heading"
      className="flex flex-col gap-4 rounded-card bg-surface p-4 shadow-card"
      data-testid="grant-form"
    >
      <h2 id="grant-form-heading" className="text-lg font-bold">
        {GRANT_FORM_HEADING}
      </h2>
      <Input
        id="grant-email"
        type="email"
        autoComplete="off"
        inputMode="email"
        label={GRANTEE_EMAIL_LABEL}
        hint={GRANTEE_EMAIL_HINT}
        value={form.email}
        error={errors.email}
        onChange={(event) => update("email", event.target.value)}
      />
      <ChoiceGroup<GrantRole>
        idPrefix="grant-role"
        label={ROLE_LABEL}
        options={roles}
        value={form.role}
        onChange={changeRole}
      />
      {roleDescription ? (
        <p className="-mt-2 text-sm text-muted" data-testid="role-description">
          {roleDescription}
        </p>
      ) : null}
      {isMinor ? (
        <p className="rounded-card bg-primary-soft px-3 py-2 text-sm" data-testid="minor-approval-line">
          {form.role === "guardian" ? MINOR_GUARDIAN_ROLE_LINE : MINOR_APPROVAL_LINE}
        </p>
      ) : null}
      {teamOptions.length > 0 ? (
        <Select
          id="grant-team"
          label={SCOPE_LABEL}
          hint={SCOPE_HINT}
          options={[{ value: "", label: SCOPE_PERSONAL_OPTION }, ...teamOptions.map((team) => ({ value: team.id, label: `${team.name} (${team.organization_name})` }))]}
          value={form.teamId ?? ""}
          onChange={(event) => changeTeam(event.target.value === "" ? null : event.target.value)}
        />
      ) : null}
      <CategoryToggles
        legend={CATEGORIES_LABEL}
        hint={CATEGORIES_HINT}
        value={form.categories}
        error={errors.categories}
        role={form.role}
        recordCategories={!isMinor}
        onChange={(categories) => update("categories", categories)}
      />
      {offersDigest(form.role) ? (
        <DigestToggle checked={form.digest} isMinor={isMinor} onChange={(digest) => update("digest", digest)} />
      ) : null}
      <Input
        id="grant-purpose"
        label={PURPOSE_LABEL}
        hint={PURPOSE_HINT}
        maxLength={PURPOSE_MAX_LENGTH}
        value={form.purpose}
        error={errors.purpose}
        onChange={(event) => update("purpose", event.target.value)}
      />
      <Input
        id="grant-endDate"
        type="date"
        label={END_DATE_LABEL}
        hint={END_DATE_HINT}
        min={bounds.min}
        max={bounds.max}
        value={form.endDate}
        error={errors.endDate}
        onChange={(event) => update("endDate", event.target.value)}
      />
      {save.code === EMAIL_NOT_VERIFIED ? <EmailGateNotice /> : save.error ? <ErrorMessage>{save.error}</ErrorMessage> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" loading={save.busy}>
          {SUBMIT_GRANT_LABEL}
        </Button>
        <Button variant="secondary" disabled={save.busy} onClick={onCancel}>
          {CANCEL_LABEL}
        </Button>
      </div>
    </form>
  );
}
