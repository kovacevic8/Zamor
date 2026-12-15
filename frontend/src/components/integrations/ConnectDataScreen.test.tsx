import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { deleteRecovery, getImportJob, getRecovery, importAppleHealth } from "@/lib/api/endpoints";
import {
  HEALTH_CONNECT_NOTE,
  INVALID_FILE,
  JOB_CHECK_ERROR,
  NO_FILE_CHOSEN,
  READING_LEAVE_NOTE,
  READING_STATUS,
  STILL_WORKING,
  PRIVACY_LINES,
  REMOVE_BUTTON,
  REMOVE_DONE,
  WRONG_FILE,
} from "@/lib/integrations/copy";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { IMPORT_FILE_NAMES } from "@/test/phase6Fixtures";
import { IMPORT_POLL_INTERVAL_MS, IMPORT_POLL_MAX_MS } from "@/lib/integrations/importJob";
import { ConnectDataScreen, hasAcceptedExtension, importErrorMessage, importJobErrorMessage } from "./ConnectDataScreen";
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
    // Three short steps (trim of 2026-12-03).
    expect(steps).toHaveLength(3);
    expect(steps[1]).toHaveTextContent("Tap Export All Health Data.");
    expect(screen.queryByText(/Bring in workouts, heart rate and sleep/)).toBeNull();
    expect(screen.queryByText(/Large exports can take a minute/)).toBeNull();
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
    // The 202's job id is what the screen polls.
    const accepted = await vi.mocked(importAppleHealth).mock.results[0]!.value;
    expect(vi.mocked(getImportJob)).toHaveBeenCalledWith((accepted as { job_id: string }).job_id);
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
          resolve({ job_id: "job-1", status: "processing" });
        };
      });
    });
    renderScreen();
    await user.upload(screen.getByLabelText("Apple Health export (.zip or .xml)"), fileNamed("export.xml"));
    await user.click(screen.getByRole("button", { name: "Import" }));
    expect(await screen.findByText("Uploading… 25%")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("value", "25");
    expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument();
    vi.mocked(getImportJob).mockResolvedValueOnce({
      job_id: "job-1",
      status: "done",
      source_app: "apple_health",
      counts: { workouts_new: 0, workouts_existing: 0, recovery_days: 0, recovery_existing: 0, skipped: 0 },
      batch_id: "b",
      error_code: null,
      error_message: null,
      created_at: "2026-10-11T12:00:00Z",
      finished_at: "2026-10-11T12:00:05Z",
    });
    release();
    expect(await screen.findByTestId("import-result")).toHaveTextContent("No new workouts.");
    expect(getImportJob).toHaveBeenCalledWith("job-1");
  });

  it("says the file is being read and that the athlete can leave, polling every 2 s until the job is done", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
      const { container } = renderScreen();
      await user.upload(screen.getByLabelText("Apple Health export (.zip or .xml)"), fileNamed(IMPORT_FILE_NAMES.processing));
      await user.click(screen.getByRole("button", { name: "Import" }));
      await waitFor(() => expect(screen.getByTestId("import-status")).toHaveTextContent(READING_STATUS));
      expect(screen.getByTestId("import-leave-note")).toHaveTextContent(READING_LEAVE_NOTE);
      expect(screen.getByRole("button", { name: /Import/ })).toBeDisabled();
      expect(screen.queryByRole("button", { name: "Cancel" })).toBeNull();
      await waitFor(() => expect(getImportJob).toHaveBeenCalledTimes(1));
      await vi.advanceTimersByTimeAsync(IMPORT_POLL_INTERVAL_MS);
      await waitFor(() => expect(getImportJob).toHaveBeenCalledTimes(2));
      // The job finishes on the next read.
      vi.mocked(getImportJob).mockResolvedValueOnce({
        job_id: "x",
        status: "done",
        source_app: "apple_health",
        counts: { workouts_new: 1, workouts_existing: 0, recovery_days: 0, recovery_existing: 0, skipped: 0 },
        batch_id: "b",
        error_code: null,
        error_message: null,
        created_at: "2026-10-11T12:00:00Z",
        finished_at: "2026-10-11T12:00:05Z",
      });
      await vi.advanceTimersByTimeAsync(IMPORT_POLL_INTERVAL_MS);
      expect(await screen.findByTestId("import-result")).toHaveTextContent("1 new workout to review.");
      expect(screen.queryByTestId("import-leave-note")).toBeNull();
      expect(container.textContent).not.toMatch(BANNED_WORDING);
      const calls = vi.mocked(getImportJob).mock.calls.length;
      await vi.advanceTimersByTimeAsync(IMPORT_POLL_INTERVAL_MS * 3);
      expect(getImportJob).toHaveBeenCalledTimes(calls);
    } finally {
      vi.useRealTimers();
    }
  });

  it("stops polling after about 15 minutes and says to check back later", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
      renderScreen();
      await user.upload(screen.getByLabelText("Apple Health export (.zip or .xml)"), fileNamed(IMPORT_FILE_NAMES.processing));
      await user.click(screen.getByRole("button", { name: "Import" }));
      await waitFor(() => expect(getImportJob).toHaveBeenCalled());
      await vi.advanceTimersByTimeAsync(IMPORT_POLL_MAX_MS + IMPORT_POLL_INTERVAL_MS);
      await waitFor(() => expect(screen.getByTestId("import-status")).toHaveTextContent(STILL_WORKING));
      expect(screen.getByTestId("import-leave-note")).toHaveTextContent(READING_LEAVE_NOTE);
      expect(screen.getByRole("button", { name: "Import" })).toBeEnabled();
      const calls = vi.mocked(getImportJob).mock.calls.length;
      expect(calls).toBeLessThanOrEqual(IMPORT_POLL_MAX_MS / IMPORT_POLL_INTERVAL_MS + 1);
      await vi.advanceTimersByTimeAsync(IMPORT_POLL_INTERVAL_MS * 5);
      expect(getImportJob).toHaveBeenCalledTimes(calls);
    } finally {
      vi.useRealTimers();
    }
  });

  it("stops polling when the athlete leaves the page", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
      const { unmount } = renderScreen();
      await user.upload(screen.getByLabelText("Apple Health export (.zip or .xml)"), fileNamed(IMPORT_FILE_NAMES.processing));
      await user.click(screen.getByRole("button", { name: "Import" }));
      await waitFor(() => expect(getImportJob).toHaveBeenCalledTimes(1));
      unmount();
      await vi.advanceTimersByTimeAsync(IMPORT_POLL_INTERVAL_MS * 5);
      expect(getImportJob).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it("stops polling with a plain message on an unexpected answer (the import may still finish)", async () => {
    const user = userEvent.setup();
    vi.mocked(getImportJob).mockRejectedValueOnce(new ApiError({ status: 404, code: "not_found", message: "Not found." }));
    renderScreen();
    await user.upload(screen.getByLabelText("Apple Health export (.zip or .xml)"), fileNamed("export.zip"));
    await user.click(screen.getByRole("button", { name: "Import" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(JOB_CHECK_ERROR);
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
    // Accepted (202), then the job fails: the API's message is shown.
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
    expect(importJobErrorMessage({ error_code: "import_failed", error_message: "Something went wrong reading that file. Nothing was imported." })).toBe(
      "Something went wrong reading that file. Nothing was imported.",
    );
    expect(importJobErrorMessage({ error_code: "invalid_import", error_message: null })).toBe(INVALID_FILE);
    expect(importJobErrorMessage({ error_code: "import_too_large", error_message: null })).toBe("That file is too large to import. Nothing was imported.");
    expect(importJobErrorMessage({ error_code: "import_failed", error_message: null })).toMatch(/Couldn't import that file/);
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
