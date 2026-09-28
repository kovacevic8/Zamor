import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

type CardProps = HTMLAttributes<HTMLElement> & {
  /** Semantic wrapper; use "li" inside lists and "section"/"article" for standalone blocks. */
  as?: "div" | "section" | "article" | "li";
  children: ReactNode;
};

export function Card({ as: Tag = "div", className, children, ...rest }: CardProps) {
  return (
    <Tag
      className={cn("rounded-xl border border-border bg-surface p-4 shadow-sm", className)}
      {...rest}
    >
      {children}
    </Tag>
  );
}
