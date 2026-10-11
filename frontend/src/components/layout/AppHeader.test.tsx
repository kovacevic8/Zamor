import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { navigationMock } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  me: async () => ({
    user: { id: "u1", email: "ana@example.com", created_at: "2026-01-01T00:00:00Z" },
    athlete: {
      id: "a1",
      display_name: "Ana",
      date_of_birth: "1995-05-05",
      is_minor: false,
      primary_sport: "tennis",
      handedness: "right",
      timezone: "UTC",
      units: "metric",
    },
  }),
}));

import { AppHeader } from "./AppHeader";
import { AthleteProvider } from "./AthleteProvider";

describe("AppHeader", () => {
  it("links the athlete's name to the profile and keeps Log out", async () => {
    render(
      <AthleteProvider>
        <AppHeader />
      </AthleteProvider>,
    );
    const name = await screen.findByTestId("athlete-name");
    expect(name).toHaveTextContent("Ana");
    expect(name).toHaveAttribute("href", "/you");
    expect(name.className).toContain("min-h-11");
    expect(screen.getByRole("button", { name: "Log out" })).toBeInTheDocument();
  });
});
