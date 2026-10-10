import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { navigationMock, resetNavigation, setPathname, setSearch } from "@/test/navigation";
import { runAxe } from "@/test/axe";

vi.mock("next/navigation", () => navigationMock);

import { BottomNav, LOG_SESSION_HREF, LOG_SESSION_LABEL, navHref } from "./BottomNav";

describe("navHref", () => {
  it("keeps ?start= between Trends and Body only, and only when it is a valid date", () => {
    expect(navHref("/body", "/trends", "2026-10-05")).toBe("/body?start=2026-10-05");
    expect(navHref("/trends", "/body", "2026-10-05")).toBe("/trends?start=2026-10-05");
    expect(navHref("/trends", "/trends", "2026-10-05")).toBe("/trends?start=2026-10-05");
    expect(navHref("/today", "/trends", "2026-10-05")).toBe("/today");
    expect(navHref("/history", "/body", "2026-10-05")).toBe("/history");
    expect(navHref("/body", "/today", "2026-10-05")).toBe("/body");
    expect(navHref("/body", "/trends", "not-a-date")).toBe("/body");
    expect(navHref("/body", "/trends", null)).toBe("/body");
  });
});

describe("BottomNav", () => {
  beforeEach(() => resetNavigation());

  it("has five slots: Today, Body, the + button, Trends, History", () => {
    setPathname("/today");
    render(<BottomNav />);

    const nav = screen.getByRole("navigation", { name: "Primary" });
    const links = nav.querySelectorAll("a");
    expect(links).toHaveLength(5);
    expect([...links].map((link) => link.textContent || link.getAttribute("aria-label"))).toEqual([
      "Today",
      "Body",
      LOG_SESSION_LABEL,
      "Trends",
      "History",
    ]);
    const plus = screen.getByRole("link", { name: LOG_SESSION_LABEL });
    expect(plus).toHaveAttribute("href", LOG_SESSION_HREF);
    expect(plus).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");
  });

  it("links Trends and Body to the shown week, the other items plainly", () => {
    setPathname("/trends");
    setSearch("start=2026-09-28");
    render(<BottomNav />);

    expect(screen.getByRole("link", { name: "Body" })).toHaveAttribute("href", "/body?start=2026-09-28");
    expect(screen.getByRole("link", { name: "Trends" })).toHaveAttribute("href", "/trends?start=2026-09-28");
    expect(screen.getByRole("link", { name: "Today" })).toHaveAttribute("href", "/today");
    expect(screen.getByRole("link", { name: "History" })).toHaveAttribute("href", "/history");
    expect(screen.getByRole("link", { name: LOG_SESSION_LABEL })).toHaveAttribute("href", LOG_SESSION_HREF);
    expect(screen.getByRole("link", { name: "Trends" })).toHaveAttribute("aria-current", "page");
  });

  it("links plainly from the other screens", () => {
    setPathname("/today");
    setSearch("start=2026-09-28");
    render(<BottomNav />);
    expect(screen.getByRole("link", { name: "Body" })).toHaveAttribute("href", "/body");
    expect(screen.getByRole("link", { name: "Trends" })).toHaveAttribute("href", "/trends");
  });

  it("focuses the composer when + is tapped while already on Today", async () => {
    vi.useFakeTimers();
    try {
      setPathname("/today");
      render(
        <>
          <textarea id="log-text" aria-label="What did you do today?" />
          <BottomNav />
        </>,
      );
      screen.getByRole("link", { name: LOG_SESSION_LABEL }).click();
      vi.runAllTimers();
      expect(screen.getByRole("textbox", { name: "What did you do today?" })).toHaveFocus();
    } finally {
      vi.useRealTimers();
    }
  });

  it("leaves focus alone from another screen (Today focuses the composer itself on arrival)", () => {
    vi.useFakeTimers();
    try {
      setPathname("/history");
      render(
        <>
          <textarea id="log-text" aria-label="What did you do today?" />
          <BottomNav />
        </>,
      );
      screen.getByRole("link", { name: LOG_SESSION_LABEL }).click();
      vi.runAllTimers();
      expect(screen.getByRole("textbox", { name: "What did you do today?" })).not.toHaveFocus();
    } finally {
      vi.useRealTimers();
    }
  });

  it("has no axe violations", async () => {
    setPathname("/body");
    const { container } = render(<BottomNav />);
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
