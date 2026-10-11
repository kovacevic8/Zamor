import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { AccountDeletedNotice } from "./AccountDeletedNotice";

describe("AccountDeletedNotice", () => {
  afterEach(() => {
    window.history.replaceState(null, "", "/");
  });

  it("shows the neutral message for ?account=deleted", async () => {
    window.history.replaceState(null, "", "/?account=deleted");
    render(<AccountDeletedNotice />);
    expect(await screen.findByTestId("account-deleted-notice")).toHaveTextContent("Your account has been deleted.");
    expect(screen.getByRole("status")).toHaveTextContent("Your account has been deleted.");
  });

  it("shows nothing otherwise", () => {
    window.history.replaceState(null, "", "/?src=instagram");
    render(<AccountDeletedNotice />);
    expect(screen.queryByTestId("account-deleted-notice")).toBeNull();
  });
});
