import { cn } from "@/lib/cn";
import { describeSessionBasis, sessionBasisLines, type SessionBasisInput } from "@/lib/load/basis";

/**
 * What a session's numbers rest on, in facts ("Stated: duration, effort rating. Assumed: 1
 * detail, listed with the activity."). It replaces the Low / Medium / High confidence badge on
 * the session screens (2026-12-02, docs/DESIGN.md section 16.10).
 */
export function SessionBasisNote({ session, className }: { session: SessionBasisInput; className?: string }) {
  const lines = sessionBasisLines(describeSessionBasis(session));
  if (lines.length === 0) return null;
  return (
    <p className={cn("text-[13px] leading-[18px] text-muted lg:text-sm lg:leading-5", className)} data-testid="session-basis">
      {lines.join(" ")}
    </p>
  );
}
