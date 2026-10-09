/**
 * docs/SAFETY_AND_LANGUAGE.md: load is never "risk"; no diagnosis, injury prediction or alarm
 * framing anywhere in the Phase 2 copy. Checked two ways: every string literal in the new
 * source files, and the rendered text of both screens with every panel open.
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { navigationMock, resetNavigation, setPathname, setSearch } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => ({
  logout: vi.fn().mockResolvedValue(undefined),
}));

import { PICKER_TITLE } from "./ActivityPicker";
import { BodyScreen } from "./BodyScreen";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import { WeekScreen } from "./WeekScreen";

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
];

describe("Phase 2 copy", () => {
  beforeEach(() => resetNavigation());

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

  it("renders the Week screen and its explanations without banned wording", async () => {
    const user = userEvent.setup();
    setPathname("/week");
    setSearch("start=2026-10-05");
    render(<WeekScreen />);
    await screen.findByText("Estimated weekly total");

    const buttons = screen.getAllByRole("button", { name: EXPLAIN_BUTTON_LABEL });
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

  it("renders the Body screen, a breakdown, its explanation and the picker without banned wording", async () => {
    const user = userEvent.setup();
    setPathname("/body");
    setSearch("start=2026-10-05");
    render(<BodyScreen />);
    await screen.findByRole("heading", { name: "Estimated exposure by region" });
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);

    await user.click(screen.getByRole("button", { name: /^Shoulder:/ }));
    const breakdown = screen.getByRole("heading", { level: 2, name: "Shoulder" }).closest("section")!;
    await user.click(within(breakdown).getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    await user.click(screen.getByRole("button", { name: "Done" }));

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    await within(screen.getByRole("dialog")).findByRole("list", { name: "Activities" });
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });
});
