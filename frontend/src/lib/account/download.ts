/**
 * Saves a downloaded blob through a temporary object URL and an `<a download>` click, so the
 * file comes from the same-origin, cookie-authenticated fetch (no token in a URL, nothing stored
 * on the server). The object URL is revoked right after the click has been handled.
 */
import type { ExportFormat } from "@/lib/api/types";

const EXTENSIONS: Record<ExportFormat, string> = { json: "json", csv: "zip", pdf: "pdf" };

/** The name to save under when the API sent no `Content-Disposition` filename. */
export function fallbackExportFilename(format: ExportFormat): string {
  return `zamor-export.${EXTENSIONS[format]}`;
}

export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.rel = "noopener";
  link.style.display = "none";
  document.body.appendChild(link);
  try {
    link.click();
  } finally {
    link.remove();
    // Some browsers read the URL after click() returns; revoke on the next task.
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }
}
