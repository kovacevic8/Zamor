import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SubmitErrorMessage, retryHint } from "./SubmitErrorMessage";

describe("retryHint", () => {
  it("phrases the wait in seconds, minutes or hours, or not at all", () => {
    expect(retryHint(undefined)).toBeNull();
    expect(retryHint(0)).toBeNull();
    expect(retryHint(45)).toBe("You can try again in about 45 seconds.");
    expect(retryHint(600)).toBe("You can try again in about 10 minutes.");
    expect(retryHint(89 * 60)).toBe("You can try again in about 89 minutes.");
    expect(retryHint(90 * 60)).toBe("You can try again in about 2 hours.");
    expect(retryHint(3 * 3600 + 600)).toBe("You can try again in about 3 hours.");
  });
});

describe("SubmitErrorMessage", () => {
  it("adds the retry hint to rate_limited when retryAfter is known", () => {
    render(
      <SubmitErrorMessage
        error={{ code: "rate_limited", message: "Too many login attempts.", retryAfter: 30 }}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Too many login attempts. You can try again in about 30 seconds.",
    );
  });

  it("shows just the message when the wait is unknown", () => {
    render(<SubmitErrorMessage error={{ code: "rate_limited", message: "Too many login attempts." }} />);
    expect(screen.getByRole("alert")).toHaveTextContent(/^Too many login attempts\.$/);
  });
});
