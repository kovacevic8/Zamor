"use client";

import Link from "next/link";
import { useEffect, useRef, type ReactNode } from "react";
import { Spinner } from "@/components/ui";

const ACTION_CLASS =
  "inline-flex min-h-11 items-center justify-center rounded-button bg-primary px-4 py-2 text-base font-semibold text-primary-foreground hover:bg-primary-strong";

/**
 * The page body of an emailed-link screen: a heading that takes focus whenever it changes (so a
 * screen reader hears the outcome), the text, and one link to go on.
 */
export function LinkResult({
  title,
  busy,
  children,
  action,
  tone = "info",
  testId,
}: {
  title: string;
  busy?: string;
  children?: ReactNode;
  action?: { href: string; label: string };
  tone?: "info" | "error";
  testId?: string;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (!busy) heading.current?.focus();
  }, [title, busy]);

  return (
    <div className="flex flex-col gap-4" data-testid={testId}>
      <h1 ref={heading} tabIndex={-1} className="text-[28px] leading-tight font-black tracking-tight italic">
        {title}
      </h1>
      {busy ? (
        <div className="flex items-center gap-3 text-sm" role="status">
          <Spinner label={busy} />
          <span>{busy}</span>
        </div>
      ) : null}
      {children ? (
        <div
          role={tone === "error" ? "alert" : undefined}
          className={tone === "error" ? "rounded-lg border border-error bg-error-soft px-4 py-3 text-sm" : "text-sm"}
        >
          {children}
        </div>
      ) : null}
      {action ? (
        <div>
          <Link href={action.href} className={ACTION_CLASS}>
            {action.label}
          </Link>
        </div>
      ) : null}
    </div>
  );
}
