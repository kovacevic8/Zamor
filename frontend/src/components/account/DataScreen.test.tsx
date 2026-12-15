import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));
vi.mock("@/lib/account/download", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/account/download")>()),
  saveBlob: vi.fn(),
}));

import { ApiError } from "@/lib/api/client";
import { exportAccount, logout } from "@/lib/api/endpoints";
import { saveBlob } from "@/lib/account/download";
import { EXPORT_ERROR, EXPORT_INCLUDES, EXPORT_PRIVACY_LINE } from "@/lib/account/copy";
import { FIXTURE_EXPORT_LIMIT, resetFixtureState } from "@/test/fixtureEndpoints";
import { DataScreen } from "./DataScreen";

function renderData() {
  return render(
    <main>
      <DataScreen />
    </main>,
  );
}

describe("DataScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/you/data");
    resetFixtureState();
    vi.mocked(saveBlob).mockClear();
  });

  afterEach(() => {
    vi.mocked(exportAccount).mockReset();
  });

  it("offers three formats with plain descriptions, the privacy line and the way to delete", async () => {
    const { container } = renderData();
    expect(screen.getByRole("heading", { level: 1, name: "Your data" })).toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Choose a format" });
    const buttons = within(list).getAllByRole("button");
    expect(buttons.map((b) => b.textContent)).toEqual([
      "Download JSONComplete record, one file↓",
      "Download CSVComplete record, spreadsheets in a .zip↓",
      "Download PDFSummary of the last 12 weeks, not the complete record↓",
    ]);
    expect(screen.getByText(EXPORT_PRIVACY_LINE)).toBeInTheDocument();
    // The full list is behind a disclosure, closed until asked for (trim of 2026-12-03).
    const disclosure = screen.getByTestId("export-includes-disclosure");
    expect(disclosure).not.toHaveAttribute("open");
    expect(within(disclosure).getByText("What's included")).toBeInTheDocument();
    const includes = within(disclosure).getByTestId("export-includes");
    expect(within(includes).getAllByRole("listitem", { hidden: true }).map((item) => item.textContent)).toEqual([...EXPORT_INCLUDES]);
    expect(screen.queryByText(/Download a copy of everything Zamor holds/)).toBeNull();
    expect(screen.queryByText(/CSV comes as a \.zip file/)).toBeNull();
    expect(screen.getByRole("link", { name: /Delete my account/ })).toHaveAttribute("href", "/you/data/delete");
    expect(screen.getByText(/straight away\. It can't be undone\. Backup copies are removed within 14 days\./)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Back to You/ })).toHaveAttribute("href", "/you");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("downloads the file under the API's filename and announces it", async () => {
    const original = vi.mocked(exportAccount).getMockImplementation()!;
    let release: () => void = () => undefined;
    vi.mocked(exportAccount).mockImplementationOnce(
      (format) => new Promise((resolve) => (release = () => resolve(original(format)))),
    );
    const user = userEvent.setup();
    renderData();
    await user.click(screen.getByTestId("export-json"));
    expect(screen.getByTestId("export-status")).toHaveTextContent("Preparing your JSON file…");
    expect(screen.getByTestId("export-json")).toHaveAttribute("aria-busy", "true");
    for (const button of screen.getAllByRole("button")) expect(button).toBeDisabled();
    release();
    await waitFor(() => expect(screen.getByTestId("export-status")).toHaveTextContent("Downloaded zamor-export-2026-10-10.json."));
    expect(exportAccount).toHaveBeenCalledWith("json");
    expect(saveBlob).toHaveBeenCalledTimes(1);
    const [blob, name] = vi.mocked(saveBlob).mock.calls[0]!;
    expect(name).toBe("zamor-export-2026-10-10.json");
    expect(blob.type).toBe("application/json");

    await user.click(screen.getByTestId("export-csv"));
    await waitFor(() => expect(screen.getByTestId("export-status")).toHaveTextContent("Downloaded zamor-export-2026-10-10.zip."));
    await user.click(screen.getByTestId("export-pdf"));
    await waitFor(() => expect(screen.getByTestId("export-status")).toHaveTextContent("Downloaded zamor-export-2026-10-10.pdf."));
  });

  it("uses a fallback name when the API sends none", async () => {
    vi.mocked(exportAccount).mockResolvedValueOnce({ blob: new Blob(["%PDF"]), filename: null });
    const user = userEvent.setup();
    renderData();
    await user.click(screen.getByTestId("export-pdf"));
    await waitFor(() => expect(saveBlob).toHaveBeenCalledWith(expect.any(Blob), "zamor-export.pdf"));
  });

  it("says when the next download is possible after the hourly limit", async () => {
    const user = userEvent.setup();
    renderData();
    for (let i = 0; i < FIXTURE_EXPORT_LIMIT; i += 1) {
      await user.click(screen.getByTestId("export-json"));
      await waitFor(() => expect(screen.getByTestId("export-json")).toBeEnabled());
    }
    await user.click(screen.getByTestId("export-json"));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("You've downloaded several copies in the last hour. You can download again in about 45 minutes.");
    expect(saveBlob).toHaveBeenCalledTimes(FIXTURE_EXPORT_LIMIT);
    expect(screen.getByTestId("export-json")).toBeEnabled();
  });

  it("shows a retryable error for other failures and goes to login when the session ended", async () => {
    vi.mocked(exportAccount).mockRejectedValueOnce(new ApiError({ status: 500, code: "http_error", message: "boom" }));
    const user = userEvent.setup();
    renderData();
    await user.click(screen.getByTestId("export-json"));
    expect(await screen.findByRole("alert")).toHaveTextContent(EXPORT_ERROR);
    expect(saveBlob).not.toHaveBeenCalled();

    vi.mocked(exportAccount).mockRejectedValueOnce(new ApiError({ status: 401, code: "not_authenticated", message: "x" }));
    await user.click(screen.getByTestId("export-json"));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fyou%2Fdata"));
    expect(logout).toHaveBeenCalled();
  });
});
