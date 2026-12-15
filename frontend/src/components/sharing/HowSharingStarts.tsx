import { HOW_SHARING_STARTS, sharingStartSteps } from "@/lib/sharing/copy";

/**
 * Shown to an adult nobody shares with yet (the supporter home and "Shared with you"): one
 * short line and three steps, in place of a paragraph (trim of 2026-12-03). The email is the
 * one the athlete has to type, so it is printed.
 */
export function HowSharingStarts({ email, className }: { email: string | null | undefined; className?: string }) {
  return (
    <div className={className} data-testid="how-sharing-starts">
      <p>{HOW_SHARING_STARTS}</p>
      <ol className="mt-1 list-decimal pl-5 text-left">
        {sharingStartSteps(email).map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
    </div>
  );
}
