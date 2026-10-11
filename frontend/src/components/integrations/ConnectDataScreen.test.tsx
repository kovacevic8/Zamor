import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { deleteRecovery, getRecovery, importAppleHealth } from "@/lib/api/endpoints";
import {
  HEALTH_CONNECT_NOTE,
  INVALID_FILE,
  NO_FILE_CHOSEN,
  PRIVACY_LINES,
  REMOVE_BUTTON,
  REMOVE_DONE,
  WRONG_FILE,
} from "@/lib/integrations/copy";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { IMPORT_FILE_NAMES } from "@/test/phase6Fixtures";
import { ConnectDataScreen, hasAcceptedExtension, importErrorMessage } from "./ConnectDataScreen";
import { ApiError } from "@/lib/api/client";

function renderScreen() {
  return render(
    <main>
      <ConnectDataScreen />
    </main>,
  );
}

function fileNamed(name: string): File {
  return new File(["<HealthData/>"], name, { type: name.endsWith(".xml") ? "text/xml" : "application/zip" });
}

describe("ConnectDataScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/you/connections");
    resetFixtureState();
  });

  it("explains how to get the file, what is kept, and that Health Connect needs the phone app", async () => {
    const { container } = renderScreen();
    expect(screen.getByRole("heading", { level: 1, name: "Connect data" })).toBeInTheDocument();
    const steps = within(screen.getByTestId("how-to-steps")).getAllByRole("listitem");
    expect(steps).toHaveLength(4);
    expect(steps[1]).toHaveTextContent("Tap your profile picture, then Export All Health Data.");
    for (const line of PRIVACY_LINES) expect(screen.getByText(line)).toBeInTheDocument();
    expect(screen.getByTestId("health-connect-note")).toHaveTextContent(HEALTH_CONNECT_NOTE);
    expect(screen.getByLabelText("Apple Health export (.zip or .xml)")).toHaveAttribute("accept", expect.stringContaining(".zip"));
    expect(screen.getByRole("link", { name: /Review imported workouts/ })).toHaveAttribute("href", "/you/connections/workouts");
    expect(screen.getByRole("link", { name: /Back to You/ })).toHaveAttribute("href", "/you");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("uploads the file and shows the counts in plain words, with a way to review the new workouts", async () => {
    const user = userEvent.setup();
    const { container } = renderScreen();
    await user.upload(screen.getByLabelText("Apple Health export (.zip or .xml)"), fileNamed("export.zip"));
    await user.click(screen.getByRole("button", { name: "Import" }));
    const result = await screen.findByTestId("import-result");
    expect(within(result).getByRole("heading", { name: "Import finished" })).toHaveFocus();
    expect(result).toHaveTextContent("4 new workouts to review.");
    expect(result).toHaveTextContent("1 workout was already here.");
    expect(result).toHaveTextContent("6 new heart rate and sleep values");
    expect(result).toHaveTextContent("2 items were skipped");
    expect(within(result).getByRole("link", { name: /Review 4 workouts/ })).toHaveAttribute("href", "/you/connections/workouts");
    expect(vi.mocked(importAppleHealth)).toHaveBeenCalledTimes(1);
    expect(vi.mocked(importAppleHealth).mock.calls[0]![0].name).toBe("export.zip");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows upload progress while the file is on its way", async () => {
    const user = userEvent.setup();
    let release: () => void = () => undefined;
    vi.mocked(importAppleHealth).mockImplementationOnce((file, options) => {
      options?.onProgress?.({ loaded: 25, total: 100 });
      return new Promise((resolve) => {
        release = () => {
          options?.onProgress?.({ loaded: 100, total: 100 });
          resolve({ batch_id: "b", source_app: "apple_health", counts: { workouts_new: 0, workouts_existing: 0, recovery_days: 0, recovery_existing: 0, skipped: 0 } });
        };
      });
    });
    renderScreen();
    await user.upload(screen.getByLabelText("Apple Health export (.zip or .xml)"), fileNamed("export.xml"));
    await user.click(screen.getByRole("button", { name: "Import" }));
    expect(await screen.findByText("Uploading… 25%")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("value", "25");
    expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument();
    release();
    expect(await screen.findByTestId("import-result")).toHaveTextContent("No new workouts.");
  });

  it("refuses a file that is not .zip or .xml before uploading, and asks for a file when none is chosen", async () => {
    const user = userEvent.setup({ applyAccept: false });
    renderScreen();
    await user.click(screen.getByRole("button", { name: "Import" }));
    expect(screen.getByTestId("file-error")).toHaveTextContent(NO_FILE_CHOSEN);
    await user.upload(screen.getByLabelText("Apple Health export (.zip or .xml)"), fileNamed("holiday.jpg"));
    expect(screen.getByTestId("file-error")).toHaveTextContent(WRONG_FILE);
    expect(screen.getByLabelText("Apple Health export (.zip or .xml)")).toHaveAttribute("aria-invalid", "true");
    await user.click(screen.getByRole("button", { name: "Import" }));
    expect(importAppleHealth).not.toHaveBeenCalled();
  });

  it.each([
    [IMPORT_FILE_NAMES.tooLarge, "That file is too large to import (the limit is 512 MB). Nothing was imported."],
    [IMPORT_FILE_NAMES.invalid, INVALID_FILE],
    [IMPORT_FILE_NAMES.unsupported, WRONG_FILE],
    [IMPORT_FILE_NAMES.rateLimited, "You've imported several files in the last hour. You can try again in about 30 minutes."],
  ])("shows a plain error for %s", async (name, message) => {
    const user = userEvent.setup();
    renderScreen();
    await user.upload(screen.getByLabelText("Apple Health export (.zip or .xml)"), fileNamed(name));
    await user.click(screen.getByRole("button", { name: "Import" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.queryByTestId("import-result")).toBeNull();
  });

  it("maps errors and extensions", () => {
    expect(hasAcceptedExtension("export.XML")).toBe(true);
    expect(hasAcceptedExtension("export.zip")).toBe(true);
    expect(hasAcceptedExtension("export.zip.pdf")).toBe(false);
    expect(importErrorMessage(new Error("boom"))).toMatch(/Couldn't import that file/);
    expect(importErrorMessage(new ApiError({ status: 413, code: "http_error", message: "x" }))).toBe("That file is too large to import. Nothing was imported.");
    expect(importErrorMessage(new ApiError({ status: 0, code: "network_error", message: "Offline." }))).toBe("Offline.");
  });

  it("deletes the imported heart rate and sleep values after a confirmation", async () => {
    const user = userEvent.setup();
    const { container } = renderScreen();
    await user.click(screen.getByRole("button", { name: REMOVE_BUTTON }));
    const confirm = screen.getByRole("group", { name: "Delete these values?" });
    await user.click(within(confirm).getByRole("button", { name: "Cancel" }));
    expect(deleteRecovery).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: REMOVE_BUTTON }));
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: "Yes, delete them" }));
    await waitFor(() => expect(screen.getByTestId("remove-status")).toHaveTextContent(REMOVE_DONE));
    expect(deleteRecovery).toHaveBeenCalledWith("apple_health");
    const recovery = await vi.mocked(getRecovery)();
    expect(recovery.metrics.every((metric) => metric.series.length === 0)).toBe(true);
  });
});
