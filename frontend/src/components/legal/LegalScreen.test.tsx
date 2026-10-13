import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { LEGAL_COPY } from "@/lib/legal/copy";
import { runAxe } from "@/test/axe";
import { LEGAL_PRIVACY_TEMPLATE_FIXTURE, LEGAL_TERMS_FIXTURE } from "@/test/legalFixtures";
import { BANNED_WORDING } from "@/test/wording";
import { LegalScreen } from "./LegalScreen";

const getLegalDocument = vi.fn();
vi.mock("@/lib/api/endpoints", () => ({ getLegalDocument: (kind: string) => getLegalDocument(kind) }));

beforeEach(() => {
  getLegalDocument.mockReset();
});

describe("LegalScreen", () => {
  it("renders the privacy template with the draft notice, its own title and the version", async () => {
    getLegalDocument.mockResolvedValue(LEGAL_PRIVACY_TEMPLATE_FIXTURE);
    const { container } = render(<LegalScreen kind="privacy" />);

    // The loading state already shows the fixed title; wait for the document itself.
    expect(await screen.findByText(`Version ${LEGAL_PRIVACY_TEMPLATE_FIXTURE.version}`)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Privacy policy" })).toBeInTheDocument();
    expect(getLegalDocument).toHaveBeenCalledWith("privacy");
    expect(screen.getByRole("note")).toHaveTextContent("This is a draft and will be replaced before launch.");
    // The leading "# Privacy policy" became the page's h1; "##" sections are h2 under it.
    expect(screen.getByRole("heading", { level: 2, name: "What we store" })).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    const list = screen.getByRole("list");
    expect(within(list).getAllByRole("listitem")).toHaveLength(3);
    expect(screen.getByText("private by default").tagName).toBe("STRONG");
    expect(screen.getByRole("link", { name: "privacy@example.com" })).toHaveAttribute("href", "mailto:privacy@example.com");
    expect(screen.getByRole("link", { name: "terms" })).toHaveAttribute("href", "/terms");
    // The HTML comment is shown as text, never parsed.
    expect(container.innerHTML).not.toContain("<!--");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("renders a non-template document without the notice and never as HTML", async () => {
    getLegalDocument.mockResolvedValue(LEGAL_TERMS_FIXTURE);
    const { container } = render(<LegalScreen kind="terms" />);

    expect(await screen.findByText(`Version ${LEGAL_TERMS_FIXTURE.version}`)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Terms of use" })).toBeInTheDocument();
    expect(screen.queryByTestId("legal-draft-notice")).not.toBeInTheDocument();
    expect(screen.getByText(/Load numbers are estimates\./)).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
    expect(screen.getByText(/<script>alert\(1\)<\/script>/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "bad link" })).not.toBeInTheDocument();
    for (const link of container.querySelectorAll("a")) {
      expect(link.getAttribute("href") ?? "").not.toMatch(/^javascript:/i);
    }
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows a retry when the document can't be loaded", async () => {
    const user = userEvent.setup();
    getLegalDocument.mockRejectedValueOnce(new ApiError({ status: 0, code: "network_error", message: "offline" }));
    getLegalDocument.mockResolvedValueOnce(LEGAL_TERMS_FIXTURE);
    render(<LegalScreen kind="terms" />);

    expect(await screen.findByRole("alert")).toHaveTextContent(LEGAL_COPY.loadFailed);
    await user.click(screen.getByRole("button", { name: LEGAL_COPY.retry }));
    expect(await screen.findByText(/Load numbers are estimates\./)).toBeInTheDocument();
    expect(getLegalDocument).toHaveBeenCalledTimes(2);
  });

  it("uses plain wording in its own copy", () => {
    const own = JSON.stringify(LEGAL_COPY);
    expect(own).not.toMatch(BANNED_WORDING);
  });
});
