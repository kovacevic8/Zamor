"use client";

import { useEffect } from "react";

/**
 * The page's enter motion (the handoff's script): blocks marked `.rv` rise and fade in as they
 * enter the screen, 70 ms apart, and statements marked `.wr` light up word by word. The page is
 * fully visible until this runs, and stays so under prefers-reduced-motion or without
 * IntersectionObserver: only then is `data-anim` set on the wrapper, which is what hides
 * anything.
 */
export function LandingMotion() {
  useEffect(() => {
    const root = document.querySelector<HTMLElement>(".z");
    if (!root || typeof window.IntersectionObserver !== "function") return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    root.setAttribute("data-anim", "");
    const observer = new IntersectionObserver(
      (entries) => {
        let order = 0;
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          const element = entry.target as HTMLElement;
          if (element.classList.contains("rv")) {
            element.style.transitionDelay = `${String(order * 70)}ms`;
            order += 1;
          }
          element.setAttribute("data-in", "");
          observer.unobserve(element);
        }
      },
      { threshold: 0.05, rootMargin: "0px 0px -5% 0px" },
    );
    const targets = root.querySelectorAll<HTMLElement>(".rv, .wr");
    for (const element of targets) observer.observe(element);
    return () => {
      observer.disconnect();
      root.removeAttribute("data-anim");
      for (const element of targets) element.removeAttribute("data-in");
    };
  }, []);
  return null;
}
