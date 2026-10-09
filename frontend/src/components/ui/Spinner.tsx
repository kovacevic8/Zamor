import { cn } from "@/lib/cn";

type SpinnerProps = {
  /** Announced to screen readers. Keep it short: "Loading", "Saving". */
  label?: string;
  size?: "sm" | "md";
  className?: string;
};

export function Spinner({ label = "Loading", size = "md", className }: SpinnerProps) {
  const px = size === "sm" ? "h-4 w-4" : "h-6 w-6";
  return (
    <span role="status" aria-label={label} className={cn("inline-flex", className)}>
      <svg
        className={cn("animate-spin", px)}
        viewBox="0 0 24 24"
        fill="none"
        aria-hidden="true"
        focusable="false"
      >
        <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity="0.25" strokeWidth="3" />
        <path
          d="M21 12a9 9 0 0 0-9-9"
          stroke="currentColor"
          strokeWidth="3"
          strokeLinecap="round"
        />
      </svg>
    </span>
  );
}
