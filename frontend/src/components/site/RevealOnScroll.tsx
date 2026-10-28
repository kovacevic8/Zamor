"use client";

import { useEffect } from "react";

/** Elements opted in to the scroll reveal. */
const SELECTOR = ".site-reveal";

/**
 * The website's scroll reveal (rise + blur-in as a block enters the viewport). Content is
 * visible by default: only blocks that start below the fold are hidden, and only after this
 * script runs, so the page reads fully without JavaScript, in tests and in screenshots. Under
 * prefers-reduced-motion, or without IntersectionObserver, nothing is touched.
 */
export function RevealOnScroll() {
  useEffect(() => {
    if (typeof window.IntersectionObserver !== "function") return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;

    const below = Array.from(document.querySelectorAll<HTMLElement>(SELECTOR)).filter(
      (element) => element.getBoundingClientRect().top > window.innerHeight,
    );
    const observer = new IntersectionObserver(
      (entries) => {
        // Blocks entering together are staggered 60 ms apart, top to bottom.
        let order = 0;
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          const element = entry.target as HTMLElement;
          element.style.animationDelay = `${String(order * 60)}ms`;
          order += 1;
          element.classList.remove("site-reveal-pending");
          element.classList.add("site-reveal-in");
          observer.unobserve(element);
        }
      },
      { rootMargin: "0px 0px -8% 0px" },
    );
    for (const element of below) {
      element.classList.add("site-reveal-pending");
      observer.observe(element);
    }
    return () => {
      observer.disconnect();
      for (const element of below) element.classList.remove("site-reveal-pending");
    };
  }, []);

  return null;
}
