"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { SCIENCE_PATH } from "@/components/science/copy";
import { cn } from "@/lib/cn";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";
import { Zeta } from "./parts";

/**
 * The top of the page, fixed while scrolling: the black announcement bar and the header
 * (wordmark, two section links, the Science page, log in, the pill). The header turns dark while a black band is under it. On
 * phones the links and the pill give way to a menu button; the open menu is a full sheet with
 * the same links and the pill at its foot.
 */
export function Top() {
  const { announce, nav } = LANDING_COPY;
  const [menu, setMenu] = useState(false);
  const [dark, setDark] = useState(false);

  useEffect(() => {
    if (typeof window.IntersectionObserver !== "function") return;
    const under = new Set<Element>();
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) under.add(entry.target);
          else under.delete(entry.target);
        }
        setDark(under.size > 0);
      },
      // A thin strip just below the header: a band is "under it" while it crosses that strip.
      { rootMargin: `-70px 0px -${String(Math.max(0, window.innerHeight - 90))}px 0px` },
    );
    for (const band of document.querySelectorAll(".z .blk")) observer.observe(band);
    return () => observer.disconnect();
  }, []);

  const close = () => setMenu(false);
  const links = [
    [LANDING_ANCHORS.features, nav.features],
    [LANDING_ANCHORS.privacy, nav.privacy],
  ] as const;

  return (
    <div className={cn("top", dark && !menu && "dk")}>
      <a className="ann" href={`#${LANDING_ANCHORS.earlyAccess}`}>
        {announce} <span aria-hidden="true">→</span>
      </a>
      <header className="hd">
        <a className="wm" href={`#${LANDING_ANCHORS.top}`} aria-label={nav.home}>
          <Zeta />
          Zamor
        </a>
        <nav className="nav" aria-label={nav.label}>
          {links.map(([anchor, label]) => (
            <a key={anchor} href={`#${anchor}`}>
              {label}
            </a>
          ))}
          <Link href={SCIENCE_PATH}>{nav.science}</Link>
          <Link href="/login">{nav.login}</Link>
        </nav>
        <a className="pill" href={`#${LANDING_ANCHORS.earlyAccess}`}>
          {nav.cta}
        </a>
        <button className="mb" type="button" aria-label={nav.menu} aria-expanded={menu} onClick={() => setMenu((open) => !open)}>
          <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
            <path d={menu ? "M6 6l12 12M18 6L6 18" : "M4 7h16M4 12h16M4 17h16"} />
          </svg>
        </button>
      </header>
      {menu ? (
        <div className="menu">
          <nav aria-label={nav.menu}>
            {links.map(([anchor, label]) => (
              <a key={anchor} href={`#${anchor}`} onClick={close}>
                {label}
              </a>
            ))}
            <Link href={SCIENCE_PATH} onClick={close}>
              {nav.science}
            </Link>
            <Link href="/login" onClick={close}>
              {nav.login}
            </Link>
          </nav>
          <a className="pill" href={`#${LANDING_ANCHORS.earlyAccess}`} onClick={close}>
            {nav.cta}
          </a>
        </div>
      ) : null}
    </div>
  );
}
