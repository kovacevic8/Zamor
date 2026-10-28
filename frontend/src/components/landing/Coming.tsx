import type { ComponentPropsWithoutRef, ElementType, ReactNode } from "react";
import { cn } from "@/lib/cn";
import { COMING_LABEL } from "./copy";

/**
 * The visible "Coming in early access" label (docs/DESIGN.md section 8, truthful availability).
 * Text, a dashed outline and an outlined dot, so it never relies on colour. `tone` picks the ink
 * (cream sections) or white (dark sections and the hero card) variant; both pass AA.
 */
export function ComingTag({ tone = "light", className }: { tone?: "light" | "dark"; className?: string }) {
  return (
    <span
      className={cn(
        "site-mono inline-flex items-center gap-1.5 rounded-full border border-dashed px-2.5 py-1 text-[11px] leading-none tracking-[0.04em]",
        tone === "dark" ? "border-white/60 text-white" : "border-[#4F5D57] text-[#0F1F1A]",
        className,
      )}
    >
      <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full border border-current" />
      {COMING_LABEL}
    </span>
  );
}

type ComingBlockProps<T extends ElementType> = {
  as?: T;
  children: ReactNode;
} & Omit<ComponentPropsWithoutRef<T>, "as" | "children">;

/**
 * Wraps every not-yet-built feature: the element carries `data-coming="true"` and must contain a
 * `ComingTag` (the caller places it). `LandingPage.test.tsx` checks that every coming feature's
 * text sits inside such an element and that the element shows the label.
 */
export function ComingBlock<T extends ElementType = "div">({ as, children, ...rest }: ComingBlockProps<T>) {
  const Tag: ElementType = as ?? "div";
  return (
    <Tag data-coming="true" {...rest}>
      {children}
    </Tag>
  );
}
