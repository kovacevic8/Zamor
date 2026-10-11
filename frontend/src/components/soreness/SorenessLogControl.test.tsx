import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { SorenessCreateResponse, SorenessEntry } from "@/lib/phase3/types";
import { GUIDANCE_MESSAGE_FIXTURE } from "@/test/phase3Fixtures";
import { SorenessLogControl, guidanceNow } from "./SorenessLogControl";

const NONE = { show: false, reasons: [], message: null } as const;
const PERSISTENT = { show: true, reasons: ["persistent"], message: GUIDANCE_MESSAGE_FIXTURE } as SorenessCreateResponse["guidance"];

const ENTRY: SorenessEntry = {
  id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c99",
  date: "2026-10-05",
  region_id: "knee",
  region_name: "Knee (incl. patellar tendon)",
  severity: 2,
  kind: "pain",
  note: null,
  guidance: { ...NONE, reasons: [] },
};

describe("SorenessLogControl save notice", () => {
  it("prefers guidance_today, so a back-filled entry shows the guidance that applies now", () => {
    const created: SorenessCreateResponse = { ...ENTRY, guidance_today: PERSISTENT };
    expect(guidanceNow(created)).toBe(PERSISTENT);
    render(<SorenessLogControl logMode={false} onToggleLogMode={vi.fn()} lastLogged={created} />);
    expect(screen.getByTestId("guidance-message")).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
    expect(screen.getByTestId("guidance-reasons")).toHaveTextContent("Shown because of pain on 3 or more consecutive days.");
  });

  it("falls back to the entry's own guidance when guidance_today is absent", () => {
    const shown = { ...ENTRY, guidance: PERSISTENT };
    expect(guidanceNow(shown)).toBe(PERSISTENT);
    const { rerender } = render(<SorenessLogControl logMode={false} onToggleLogMode={vi.fn()} lastLogged={shown} />);
    expect(screen.getByTestId("guidance-box")).toBeInTheDocument();
    rerender(<SorenessLogControl logMode={false} onToggleLogMode={vi.fn()} lastLogged={ENTRY} />);
    expect(screen.queryByTestId("guidance-box")).not.toBeInTheDocument();
  });

  it("shows no guidance when today's says no, even if the entry's date had it", () => {
    const created: SorenessCreateResponse = { ...ENTRY, guidance: PERSISTENT, guidance_today: { ...NONE, reasons: [] } };
    render(<SorenessLogControl logMode={false} onToggleLogMode={vi.fn()} lastLogged={created} />);
    expect(screen.getByTestId("soreness-logged")).toHaveTextContent("Logged pain 2 of 10 for Knee (incl. patellar tendon).");
    expect(screen.queryByTestId("guidance-box")).not.toBeInTheDocument();
  });
});
