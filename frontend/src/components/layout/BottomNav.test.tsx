import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { navigationMock, resetNavigation, setPathname, setSearch } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);

import { BottomNav, navHref } from "./BottomNav";

describe("navHref", () => {
  it("keeps ?start= between Week and Body only, and only when it is a valid date", () => {
    expect(navHref("/body", "/week", "2026-10-05")).toBe("/body?start=2026-10-05");
    expect(navHref("/week", "/body", "2026-10-05")).toBe("/week?start=2026-10-05");
    expect(navHref("/week", "/week", "2026-10-05")).toBe("/week?start=2026-10-05");
    expect(navHref("/today", "/week", "2026-10-05")).toBe("/today");
    expect(navHref("/history", "/body", "2026-10-05")).toBe("/history");
    expect(navHref("/body", "/today", "2026-10-05")).toBe("/body");
    expect(navHref("/body", "/week", "not-a-date")).toBe("/body");
    expect(navHref("/body", "/week", null)).toBe("/body");
  });
});

describe("BottomNav", () => {
  beforeEach(() => resetNavigation());

  it("links Week and Body to the shown week, the other items plainly", () => {
    setPathname("/week");
    setSearch("start=2026-09-28");
    render(<BottomNav />);

    const nav = screen.getByRole("navigation", { name: "Primary" });
    expect(screen.getByRole("link", { name: "Body" })).toHaveAttribute("href", "/body?start=2026-09-28");
    expect(screen.getByRole("link", { name: "Week" })).toHaveAttribute("href", "/week?start=2026-09-28");
    expect(screen.getByRole("link", { name: "Today" })).toHaveAttribute("href", "/today");
    expect(screen.getByRole("link", { name: "History" })).toHaveAttribute("href", "/history");
    expect(screen.getByRole("link", { name: "Week" })).toHaveAttribute("aria-current", "page");
    expect(nav.querySelectorAll("a")).toHaveLength(4);
  });

  it("links plainly from the other screens", () => {
    setPathname("/today");
    setSearch("start=2026-09-28");
    render(<BottomNav />);
    expect(screen.getByRole("link", { name: "Body" })).toHaveAttribute("href", "/body");
    expect(screen.getByRole("link", { name: "Week" })).toHaveAttribute("href", "/week");
  });
});
