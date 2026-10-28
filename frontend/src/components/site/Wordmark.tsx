import { APP_NAME } from "@/lib/brand";
import { cn } from "@/lib/cn";

/**
 * The public site's wordmark: the "Z" mark (the app icon's shape, in the current text colour
 * with a peach bar) and "Zamor" in Geist 600. The mark is decorative; the word is the name.
 */
export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5 text-[17px] leading-none font-semibold tracking-[-0.01em]", className)}>
      <svg width="22" height="22" viewBox="0 0 64 64" aria-hidden="true" focusable="false">
        <path d="M17 17 H47 V25.5 L29.5 38.5 H47 V47 H17 V38.5 L34.5 25.5 H17 Z" fill="currentColor" />
        <rect x="17" y="51" width="30" height="5" rx="2.5" fill="#FF9F6E" />
      </svg>
      <span>{APP_NAME}</span>
    </span>
  );
}
