import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Button } from "./Button";

describe("Button", () => {
  it("defaults to type=button so it never submits a form by accident", () => {
    render(<Button>Parse</Button>);
    expect(screen.getByRole("button", { name: "Parse" })).toHaveAttribute("type", "button");
  });

  it("is disabled and busy while loading, keeping its label for screen readers", () => {
    render(<Button loading>Save session</Button>);
    const button = screen.getByRole("button", { name: /save session/i });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(screen.getByRole("status", { name: "Working" })).toBeInTheDocument();
  });
});
