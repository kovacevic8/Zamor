import Link from "next/link";
import type { ReactNode } from "react";

export const LINK_CLASS = "inline-flex min-h-11 items-center text-sm font-semibold text-primary underline-offset-2 hover:underline";
export const ROW_LINK_CLASS =
  "flex min-h-11 items-center justify-between gap-3 rounded-card bg-surface px-4 py-3 text-sm font-semibold shadow-card hover:bg-surface-muted";

export function BackLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className={`${LINK_CLASS} self-start`}>
      <span aria-hidden="true">‹&nbsp;</span>
      {children}
    </Link>
  );
}

/** A calm confirmation after an action, read out by screen readers. */
export function StatusNote({ children, testId }: { children: ReactNode; testId?: string }) {
  return (
    <p role="status" className="rounded-card bg-primary-soft px-4 py-3 text-sm" data-testid={testId}>
      {children}
    </p>
  );
}

export function SectionHeading({ id, children }: { id: string; children: ReactNode }) {
  return (
    <h2 id={id} className="text-lg font-bold">
      {children}
    </h2>
  );
}
