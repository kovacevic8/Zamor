/**
 * The shell of the public auth and legal pages: the site theme, the skip link's `main#main`,
 * the wordmark linking home, the decorative photo (auth only) and axe.
 */
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { runAxe } from "@/test/axe";
import { PublicShell } from "./PublicShell";

describe("PublicShell", () => {
  it.each(["auth", "legal"] as const)("%s: site theme, main#main, wordmark home link, axe clean", async (variant) => {
    const { container } = render(
      <PublicShell variant={variant} fontClassName="font-test">
        <h1>Page title</h1>
      </PublicShell>,
    );
    const root = container.firstElementChild as HTMLElement;
    expect(root).toHaveAttribute("data-theme", "site");
    expect(root).toHaveClass("font-test");
    const main = screen.getByRole("main");
    expect(main).toHaveAttribute("id", "main");
    expect(main).toContainElement(screen.getByRole("heading", { level: 1, name: "Page title" }));
    expect(screen.getByRole("link", { name: "Zamor" })).toHaveAttribute("href", "/");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("auth: the photo panel is decorative (alt=\"\") and adds no heading", () => {
    const { container } = render(
      <PublicShell variant="auth">
        <h1>Log in</h1>
      </PublicShell>,
    );
    const images = container.querySelectorAll("img");
    expect(images).toHaveLength(1);
    expect(images[0]).toHaveAttribute("alt", "");
    expect(screen.getAllByRole("heading")).toHaveLength(1);
  });

  it("legal: one reading column, no photo and no lists in the shell", () => {
    const { container } = render(
      <PublicShell variant="legal">
        <h1>Terms of use</h1>
      </PublicShell>,
    );
    expect(container.querySelectorAll("img")).toHaveLength(0);
    expect(screen.queryAllByRole("listitem")).toHaveLength(0);
  });
});
