/**
 * docs/SAFETY_AND_LANGUAGE.md: load is never "risk"; no diagnosis, injury prediction or alarm
 * framing anywhere in the Phase 2 copy. Checked two ways: every string literal in the Phase 2
 * source files (the load screens, Today and the session components), and the rendered text of
 * the Trends, Body, Today and session-detail screens with every panel open.
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { navigationMock, resetNavigation, setPathname, setSearch } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  getSession: async () => (await import("@/test/loadFixtures")).SESSION_DETAIL_FIXTURE,
}));

import { SessionDetailScreen } from "@/components/session/SessionDetailScreen";
import { SESSION_LOAD_HEADING } from "@/components/session/SessionLoadCard";
import { BodyThisWeek } from "@/components/today/BodyThisWeek";
import { PICKER_TITLE } from "./ActivityPicker";
import { BodyScreen } from "./BodyScreen";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import { BACK_TO_REGIONS_LABEL } from "./RegionDetail";
import { TrendsScreen } from "./TrendsScreen";

export const BANNED_WORDING = /risk|injur|danger|diagnos|red[\s-]?zone|overtrain|tendinitis|tendinopathy|prevent(?!Default)/i;

function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((entry) => {
    const path = join(dir, entry);
    if (statSync(path).isDirectory()) return walk(path);
    return /\.(ts|tsx)$/.test(entry) && !entry.endsWith(".test.ts") && !entry.endsWith(".test.tsx") ? [path] : [];
  });
}

const NEW_SOURCE_DIRS = [
  join(__dirname),
  join(__dirname, "..", "..", "lib", "load"),
  join(__dirname, "..", "session"),
  join(__dirname, "..", "..", "lib", "session"),
  join(__dirname, "..", "today"),
  join(__dirname, "..", "ui"),
  join(__dirname, "..", "layout"),
];

describe("Phase 2 copy", () => {
  beforeEach(() => {
    resetNavigation();
    window.localStorage.clear();
  });

  it("has no banned wording in any string of the new source files", () => {
    const files = NEW_SOURCE_DIRS.flatMap(walk);
    expect(files.length).toBeGreaterThan(20);
    for (const file of files) {
      const source = readFileSync(file, "utf8");
      // Everything except comments: string literals, template literals and JSX text alike.
      const withoutComments = source.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
      expect(withoutComments, file).not.toMatch(BANNED_WORDING);
    }
  });

  it("renders the Trends screen (Simple and Detailed) and its explanations without banned wording", async () => {
    const user = userEvent.setup();
    setPathname("/trends");
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);
    await screen.findByText("Estimated weekly total");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    const buttons = screen.getAllByRole("button", { name: EXPLAIN_BUTTON_LABEL });
    expect(buttons.length).toBeGreaterThanOrEqual(5);
    for (const button of buttons) {
      await user.click(button);
      expect(document.body.textContent).not.toMatch(BANNED_WORDING);
      await user.click(screen.getByRole("button", { name: "Done" }));
    }
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    // Every load number is labelled as an estimate with its unit.
    expect(document.body.textContent).toContain("Estimated");
    expect(document.body.textContent).toMatch(/\d AU\b/);
  });

  it("renders the Body screen, a region detail, its explanation and the picker without banned wording", async () => {
    const user = userEvent.setup();
    setPathname("/body");
    setSearch("start=2026-10-05");
    render(<BodyScreen />);
    await screen.findByRole("heading", { name: "Estimated exposure by region" });
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);

    await user.click(screen.getByRole("button", { name: /^Shoulder:/ }));
    const detail = screen.getByRole("region", { name: "Shoulder" });
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    await user.click(within(detail).getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    await user.click(screen.getByRole("button", { name: "Done" }));
    await user.click(screen.getByRole("button", { name: BACK_TO_REGIONS_LABEL }));

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    await within(screen.getByRole("dialog")).findByRole("list", { name: "Activities" });
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });

  it("renders Today's body section in both modes without banned wording", async () => {
    setPathname("/today");
    const { rerender } = render(<BodyThisWeek start="2026-10-05" mode="simple" panelId="p" />);
    await screen.findByText("Estimated weekly total");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    rerender(<BodyThisWeek start="2026-10-05" mode="detailed" panelId="p" />);
    await screen.findByRole("list", { name: "Regions by estimated exposure" });
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(document.body.textContent).toMatch(/\d AU\b/);
  });

  it("renders the session detail with its load card, explanation and edit form without banned wording", async () => {
    const user = userEvent.setup();
    setPathname("/sessions/0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a02");
    render(<SessionDetailScreen id="0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a02" />);
    await screen.findByRole("heading", { name: SESSION_LOAD_HEADING });
    await screen.findByText("Estimated session load");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(document.body.textContent).toMatch(/\d AU\b/);

    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    await screen.findByRole("dialog");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    await user.click(screen.getByRole("button", { name: "Done" }));

    await user.click(screen.getByRole("button", { name: "Edit session" }));
    expect(screen.getByLabelText(/^Session RPE \(0-10\)/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });
});
