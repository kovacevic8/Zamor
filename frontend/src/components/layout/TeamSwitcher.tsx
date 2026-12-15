"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { cn } from "@/lib/cn";
import { TEAM_SWITCHER_ALL, TEAM_SWITCHER_LABEL, TEAM_SWITCHER_NONE } from "@/lib/teams/copy";
import { useTeams, useTeamsChanged } from "@/lib/teams/hooks";
import { useOptionalAthlete } from "./AthleteProvider";

/**
 * The team switcher (Phase 7b): a small disclosure in the header listing the caller's teams
 * (links to `/teams/[id]`) and "All teams". Shown to adults only (every team endpoint is
 * `403 adults_only` under 18) and only once they belong to a team. Escape and a click outside
 * close it; focus returns to the button.
 */
export function TeamSwitcher() {
  const athlete = useOptionalAthlete();
  const adult = athlete !== null && !athlete.is_minor;
  const teams = useTeams(adult);
  useTeamsChanged(teams.reload);
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const buttonRef = useRef<HTMLButtonElement>(null);
  const wrapperRef = useRef<HTMLDivElement>(null);
  const items = teams.data?.items ?? [];
  const current = items.find((team) => pathname === `/teams/${team.id}`) ?? null;

  useEffect(() => {
    if (!open) return;
    function onPointer(event: MouseEvent) {
      if (wrapperRef.current && !wrapperRef.current.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onPointer);
    return () => document.removeEventListener("mousedown", onPointer);
  }, [open]);

  if (!adult || items.length === 0) return null;

  return (
    <div
      ref={wrapperRef}
      className="relative"
      onKeyDown={(event) => {
        if (event.key === "Escape" && open) {
          event.stopPropagation();
          setOpen(false);
          buttonRef.current?.focus();
        }
      }}
    >
      <button
        ref={buttonRef}
        type="button"
        aria-expanded={open}
        aria-controls={menuId}
        aria-label={`${TEAM_SWITCHER_LABEL}: ${current?.name ?? TEAM_SWITCHER_NONE}`}
        onClick={() => setOpen((value) => !value)}
        className="inline-flex min-h-11 max-w-28 items-center gap-1 rounded-full border border-border bg-surface px-3 text-sm"
        data-testid="team-switcher"
      >
        <span className="truncate">{current?.name ?? TEAM_SWITCHER_NONE}</span>
        <span aria-hidden="true">▾</span>
      </button>
      {open ? (
        <ul id={menuId} aria-label={TEAM_SWITCHER_LABEL} className="absolute right-0 z-30 mt-2 flex w-60 flex-col gap-1 rounded-card border border-border bg-surface-solid p-2 shadow-float">
          {items.map((team) => (
            <li key={team.id}>
              <Link
                href={`/teams/${team.id}`}
                aria-current={current?.id === team.id ? "page" : undefined}
                onClick={() => setOpen(false)}
                className={cn("flex min-h-11 flex-col justify-center rounded-button px-3 text-sm hover:bg-surface-muted", current?.id === team.id && "font-semibold")}
              >
                <span className="truncate">{team.name}</span>
                <span className="truncate text-xs text-muted">{team.organization_name}</span>
              </Link>
            </li>
          ))}
          <li>
            <Link href="/teams" onClick={() => setOpen(false)} className="flex min-h-11 items-center rounded-button px-3 text-sm font-semibold text-primary hover:bg-surface-muted">
              {TEAM_SWITCHER_ALL}
            </Link>
          </li>
        </ul>
      ) : null}
    </div>
  );
}
