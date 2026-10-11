import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fallbackExportFilename, saveBlob } from "./download";

describe("saveBlob", () => {
  const createObjectURL = vi.fn(() => "blob:fixture");
  const revokeObjectURL = vi.fn();

  beforeEach(() => {
    vi.useFakeTimers();
    Object.assign(URL, { createObjectURL, revokeObjectURL });
  });

  afterEach(() => {
    vi.useRealTimers();
    createObjectURL.mockClear();
    revokeObjectURL.mockClear();
  });

  it("clicks a temporary download link for an object URL, removes it and revokes the URL", () => {
    const clicks: HTMLAnchorElement[] = [];
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      clicks.push(this);
    });
    const blob = new Blob(["{}"], { type: "application/json" });
    saveBlob(blob, "zamor-export-2026-10-11.json");

    expect(createObjectURL).toHaveBeenCalledWith(blob);
    expect(clicks).toHaveLength(1);
    expect(clicks[0]!.download).toBe("zamor-export-2026-10-11.json");
    expect(clicks[0]!.getAttribute("href")).toBe("blob:fixture");
    expect(document.querySelector("a[download]")).toBeNull();
    expect(revokeObjectURL).not.toHaveBeenCalled();
    vi.runAllTimers();
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:fixture");
    click.mockRestore();
  });

  it("falls back to a name with the right extension per format", () => {
    expect(fallbackExportFilename("json")).toBe("zamor-export.json");
    expect(fallbackExportFilename("csv")).toBe("zamor-export.zip");
    expect(fallbackExportFilename("pdf")).toBe("zamor-export.pdf");
  });
});
