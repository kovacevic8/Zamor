"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { SCIENCE_LINK_LABEL, Spinner, scienceHref } from "@/components/ui";

export const PROFILE_MENU_LABEL = "Profile menu";
export const PROFILE_LINK_LABEL = "Profile";
export const LOG_OUT_LABEL = "Log out";

type ProfileMenuProps = {
  /** The athlete's display name, or null while the profile is unknown (Log out still works). */
  name: string | null;
  onLogout: () => void;
  loggingOut: boolean;
};

/**
 * The profile button of the top bar (design/zamor-handoff: "Log out moved behind the profile
 * button"): a 44px round button showing the first letter of the name, named "Profile menu" and
 * described by the athlete's name for assistive technology (the name is not part of the button's
 * name, so a control called "Import" or "Ask" is never confused with an athlete called that). It
 * is a disclosure (`aria-expanded`, `aria-controls`), not an
 * ARIA menu: it opens a short list right after it in the tab order holding a link to the profile
 * (`/you`) and a real "Log out" button. Escape and a click outside close it; Escape returns
 * focus to the button.
 */
export function ProfileMenu({ name, onLogout, loggingOut }: ProfileMenuProps) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const nameId = useId();
  const buttonRef = useRef<HTMLButtonElement>(null);
  const wrapperRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onPointer(event: MouseEvent) {
      if (wrapperRef.current && !wrapperRef.current.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onPointer);
    return () => document.removeEventListener("mousedown", onPointer);
  }, [open]);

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
        aria-label={PROFILE_MENU_LABEL}
        aria-describedby={name ? nameId : undefined}
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen((value) => !value)}
        className="app-icon-button"
        data-testid="profile-button"
      >
        {name ? (
          <span aria-hidden="true">{name.trim().charAt(0).toUpperCase()}</span>
        ) : (
          <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
            <circle cx="12" cy="9" r="3.5" />
            <path d="M5 20c0-3.6 3.1-6 7-6s7 2.4 7 6" />
          </svg>
        )}
      </button>
      {/* The button's description for assistive technology (whose menu it is); the name is shown in the menu. */}
      {name ? (
        <span id={nameId} hidden data-testid="athlete-name">
          {name}
        </span>
      ) : null}
      <ul id={listId} hidden={!open} aria-label={PROFILE_MENU_LABEL} className={open ? "app-menu absolute right-0 z-30 mt-2 flex w-60 flex-col gap-1 p-2" : undefined}>
        {name ? (
          <li>
            <Link
              href="/you"
              onClick={() => setOpen(false)}
              className="flex min-h-11 flex-col justify-center rounded-[14px] px-3 py-2 hover:bg-white/[.06]"
              data-testid="profile-link"
            >
              <span className="truncate font-medium">{name}</span>
              <span className="text-[13px] leading-[18px] text-muted">{PROFILE_LINK_LABEL}</span>
            </Link>
          </li>
        ) : null}
        <li>
          <Link
            href={scienceHref()}
            onClick={() => setOpen(false)}
            className="flex min-h-11 items-center rounded-[14px] px-3 font-medium hover:bg-white/[.06]"
            data-testid="profile-science-link"
          >
            {SCIENCE_LINK_LABEL}
          </Link>
        </li>
        <li>
          <button
            type="button"
            onClick={onLogout}
            disabled={loggingOut}
            aria-busy={loggingOut || undefined}
            className="flex min-h-11 w-full items-center gap-2 rounded-[14px] px-3 text-left font-medium text-[var(--app-link)] hover:bg-white/[.06] disabled:opacity-60"
          >
            {loggingOut ? <Spinner size="sm" label="Working" /> : null}
            <span>{LOG_OUT_LABEL}</span>
          </button>
        </li>
      </ul>
    </div>
  );
}
