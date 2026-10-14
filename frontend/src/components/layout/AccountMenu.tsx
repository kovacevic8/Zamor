"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { YOUR_DATA_HEADING } from "@/lib/account/copy";
import { cn } from "@/lib/cn";
import { useAthlete } from "./AthleteProvider";
import { useLogout } from "./useLogout";

export const ACCOUNT_MENU_LABEL = "Account menu";
export const LOG_OUT_LABEL = "Log out";

type AccountMenuProps = {
  /** "down" under a top bar (mobile header), "up" from the bottom of the sidebar. */
  placement?: "down" | "up";
  /** Prints the name next to the avatar (sidebar). */
  showName?: boolean;
  className?: string;
};

/** The first letter of the display name for the avatar ("?" before the profile loads). */
export function initialOf(name: string | null | undefined): string {
  const first = (name ?? "").trim().charAt(0);
  return first.length > 0 ? first.toLocaleUpperCase() : "?";
}

/**
 * The account menu (WAI-ARIA menu button): an initial avatar that opens a menu with the athlete's
 * name and email, then You, Your data and Log out. Enter, Space and ArrowDown open it on the first
 * item, ArrowUp on the last; arrows, Home and End move inside; Escape closes it and returns focus
 * to the button; Tab or a click outside closes it. The menu stays in the DOM while closed
 * (`hidden`), so the name is always available to tests and nothing re-mounts.
 */
export function AccountMenu({ placement = "down", showName = false, className }: AccountMenuProps) {
  const { status, athlete, user } = useAthlete();
  const { loggingOut, logOut } = useLogout();
  const [open, setOpen] = useState(false);
  const wrapperRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const pendingFocus = useRef<"first" | "last" | null>(null);
  const menuId = useId();
  const buttonId = useId();
  const name = status === "ready" ? athlete.display_name : null;

  function items(): HTMLElement[] {
    return Array.from(menuRef.current?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? []);
  }

  function openMenu(focus: "first" | "last") {
    pendingFocus.current = focus;
    setOpen(true);
  }

  function close(returnFocus: boolean) {
    setOpen(false);
    if (returnFocus) buttonRef.current?.focus();
  }

  // Focus moves into the menu once it is shown (it is `hidden` until this render commits).
  useEffect(() => {
    if (!open || pendingFocus.current === null) return;
    const list = items();
    (pendingFocus.current === "first" ? list[0] : list.at(-1))?.focus();
    pendingFocus.current = null;
  }, [open]);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: PointerEvent) {
      if (wrapperRef.current && !wrapperRef.current.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  function handleButtonKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key === "ArrowDown" || event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openMenu("first");
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      openMenu("last");
    }
  }

  function handleMenuKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const list = items();
    const index = list.indexOf(document.activeElement as HTMLElement);
    let next: number | null = null;
    if (event.key === "ArrowDown") next = (index + 1) % list.length;
    if (event.key === "ArrowUp") next = (index - 1 + list.length) % list.length;
    if (event.key === "Home") next = 0;
    if (event.key === "End") next = list.length - 1;
    if (next !== null) {
      event.preventDefault();
      list[next]?.focus();
      return;
    }
    if (event.key === "Escape") {
      event.preventDefault();
      close(true);
    } else if (event.key === "Tab") {
      setOpen(false);
    }
  }

  const itemClass =
    "flex min-h-11 w-full items-center rounded-chip px-3 text-left text-sm font-medium text-foreground hover:bg-surface-muted focus-visible:bg-surface-muted disabled:opacity-60";

  return (
    <div ref={wrapperRef} className={cn("relative", className)}>
      <button
        ref={buttonRef}
        id={buttonId}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menuId}
        // The name is not in the button's label (it is the menu's first line), so the button's
        // accessible name never collides with other controls that share words with a name.
        aria-label={ACCOUNT_MENU_LABEL}
        onClick={() => (open ? close(false) : openMenu("first"))}
        onKeyDown={handleButtonKeyDown}
        className={cn(
          "flex min-h-11 min-w-11 items-center gap-2.5 rounded-full text-left",
          showName ? "w-full rounded-button px-2 py-1.5 hover:bg-surface-muted" : "justify-center",
        )}
      >
        <span
          aria-hidden="true"
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary text-sm font-bold text-primary-foreground"
        >
          {initialOf(name)}
        </span>
        {showName ? (
          <span aria-hidden="true" className="flex min-w-0 flex-1 flex-col">
            <span className="truncate text-sm font-semibold">{name ?? "\u00a0"}</span>
            {user?.email ? <span className="truncate text-xs text-muted">{user.email}</span> : null}
          </span>
        ) : null}
      </button>
      <div
        hidden={!open}
        className={cn(
          "animate-menu-in absolute z-30 w-60 rounded-card border border-border bg-surface p-1.5 shadow-float",
          placement === "down" ? "top-full right-0 mt-2" : "bottom-full left-0 mb-2",
        )}
      >
        <div className="flex flex-col border-b border-border px-3 pt-2 pb-2.5">
          <span className="truncate text-sm font-bold" data-testid="athlete-name">
            {name ?? ""}
          </span>
          {user?.email ? <span className="truncate text-xs text-muted">{user.email}</span> : null}
        </div>
        <div ref={menuRef} id={menuId} role="menu" aria-labelledby={buttonId} onKeyDown={handleMenuKeyDown} className="flex flex-col pt-1">
          <Link href="/you" role="menuitem" tabIndex={-1} className={itemClass} onClick={() => setOpen(false)}>
            You
          </Link>
          <Link href="/you/data" role="menuitem" tabIndex={-1} className={itemClass} onClick={() => setOpen(false)}>
            {YOUR_DATA_HEADING}
          </Link>
          <button
            type="button"
            role="menuitem"
            tabIndex={-1}
            disabled={loggingOut}
            aria-busy={loggingOut || undefined}
            className={itemClass}
            onClick={() => void logOut()}
          >
            {LOG_OUT_LABEL}
          </button>
        </div>
      </div>
    </div>
  );
}
