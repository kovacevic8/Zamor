import { APP_NAME } from "@/lib/brand";
import { cn } from "@/lib/cn";
import { ZetaMark } from "./ZetaMark";

/**
 * The public site's wordmark: the zeta mark (`ZetaMark`, the app icon's shape, in the text colour) and
 * "Zamor" in Geist 600. The mark is decorative; the word is the name.
 */
export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5 text-[17px] leading-none font-semibold tracking-[-0.01em]", className)}>
      <ZetaMark className="h-[22px] w-[22px]" />
      <span>{APP_NAME}</span>
    </span>
  );
}
