import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WAITLIST_COPY } from "@/lib/waitlist";
import { runAxe } from "@/test/axe";
import { EarlyAccessForm } from "./EarlyAccessForm";

function jsonResponse(status: number, body: unknown, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
}

/** Resolves on the next submit; lets a test observe the pending state. */
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => {
    resolve = r;
  });
  return { promise, resolve };
}

async function fillValid(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Email"), "Ana.K@Example.com");
  await user.click(screen.getByLabelText("I'm 13 or older"));
}

describe("EarlyAccessForm", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders a labelled email field, a required age checkbox and a Join button", async () => {
    const { container } = render(<EarlyAccessForm />);

    const email = screen.getByLabelText("Email");
    expect(email).toHaveAttribute("type", "email");
    expect(email).toBeRequired();
    const age = screen.getByLabelText("I'm 13 or older");
    expect(age).toHaveAttribute("type", "checkbox");
    expect(age).toBeRequired();
    expect(screen.getByRole("button", { name: "Join" })).toHaveAttribute("type", "submit");
    expect(screen.getByRole("status")).toHaveAttribute("aria-live", "polite");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("does not send anything until the email is valid and the box is ticked", async () => {
    const user = userEvent.setup();
    render(<EarlyAccessForm />);

    await user.click(screen.getByRole("button", { name: "Join" }));
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByText(WAITLIST_COPY.invalidEmail)).toBeInTheDocument();
    expect(screen.getByText(WAITLIST_COPY.ageRequired)).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveFocus();
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("I'm 13 or older")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("I'm 13 or older")).toHaveAccessibleDescription(WAITLIST_COPY.ageRequired);

    await user.type(screen.getByLabelText("Email"), "not-an-email");
    await user.click(screen.getByRole("button", { name: "Join" }));
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByText(WAITLIST_COPY.invalidEmail)).toBeInTheDocument();

    await user.clear(screen.getByLabelText("Email"));
    await user.type(screen.getByLabelText("Email"), "ana@example.com");
    await user.click(screen.getByRole("button", { name: "Join" }));
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.queryByText(WAITLIST_COPY.invalidEmail)).not.toBeInTheDocument();
    expect(screen.getByText(WAITLIST_COPY.ageRequired)).toBeInTheDocument();
    expect(screen.getByLabelText("I'm 13 or older")).toHaveFocus();
  });

  it("clears a field's message as soon as it changes", async () => {
    const user = userEvent.setup();
    render(<EarlyAccessForm />);

    await user.click(screen.getByRole("button", { name: "Join" }));
    expect(screen.getByText(WAITLIST_COPY.ageRequired)).toBeInTheDocument();
    await user.click(screen.getByLabelText("I'm 13 or older"));
    expect(screen.queryByText(WAITLIST_COPY.ageRequired)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Email"), "a");
    expect(screen.queryByText(WAITLIST_COPY.invalidEmail)).not.toBeInTheDocument();
  });

  it("posts the normalised email with age_confirmed and source landing, shows pending, then the success message", async () => {
    const user = userEvent.setup();
    const response = deferred<Response>();
    fetchMock.mockReturnValue(response.promise);
    render(<EarlyAccessForm />);

    await fillValid(user);
    await user.click(screen.getByRole("button", { name: "Join" }));

    const button = screen.getByRole("button", { name: /Join|Working/ });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/waitlist");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(init?.body as string)).toEqual({
      email: "ana.k@example.com",
      age_confirmed: true,
      source: "landing",
    });

    response.resolve(jsonResponse(202, { status: "accepted" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(WAITLIST_COPY.success));
    expect(screen.queryByRole("button", { name: "Join" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Email")).not.toBeInTheDocument();
  });

  it("sends source instagram when the page was opened with ?src=instagram (any case), landing otherwise", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValue(jsonResponse(202, { status: "accepted" }));
    window.history.replaceState(null, "", "/?src=Instagram");
    try {
      const { unmount } = render(<EarlyAccessForm />);
      await fillValid(user);
      await user.click(screen.getByRole("button", { name: "Join" }));
      await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
      expect(JSON.parse(fetchMock.mock.calls[0]![1]?.body as string)).toMatchObject({ source: "instagram" });
      unmount();
    } finally {
      window.history.replaceState(null, "", "/");
    }

    fetchMock.mockClear();
    window.history.replaceState(null, "", "/?src=tiktok");
    try {
      render(<EarlyAccessForm />);
      await fillValid(user);
      await user.click(screen.getByRole("button", { name: "Join" }));
      await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
      expect(JSON.parse(fetchMock.mock.calls[0]![1]?.body as string)).toMatchObject({ source: "landing" });
    } finally {
      window.history.replaceState(null, "", "/");
    }
  });

  it("shows the age message under the checkbox on 422 age_confirmation_required", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValue(
      jsonResponse(422, { detail: { code: "age_confirmation_required", message: "server wording" } }),
    );
    render(<EarlyAccessForm />);

    await fillValid(user);
    await user.click(screen.getByRole("button", { name: "Join" }));

    expect(await screen.findByText(WAITLIST_COPY.ageRequired)).toBeInTheDocument();
    expect(screen.getByLabelText("I'm 13 or older")).toHaveFocus();
    expect(screen.queryByText("server wording")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Join" })).toBeEnabled();
  });

  it("shows the email message under the field on a 422 validation error", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValue(
      jsonResponse(422, {
        detail: [{ loc: ["body", "email"], msg: "value is not a valid email address", type: "value_error" }],
      }),
    );
    render(<EarlyAccessForm />);

    await fillValid(user);
    await user.click(screen.getByRole("button", { name: "Join" }));

    expect(await screen.findByText(WAITLIST_COPY.invalidEmail)).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveFocus();
    expect(screen.getByLabelText("Email")).toHaveAccessibleDescription(WAITLIST_COPY.invalidEmail);
  });

  it("shows the rate-limit message in the live region on 429", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValue(
      jsonResponse(429, { detail: { code: "rate_limited", message: "server wording" } }, { "Retry-After": "120" }),
    );
    render(<EarlyAccessForm />);

    await fillValid(user);
    await user.click(screen.getByRole("button", { name: "Join" }));

    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(WAITLIST_COPY.rateLimited));
    expect(screen.getByRole("button", { name: "Join" })).toBeEnabled();
  });

  it("shows the generic retry message for any other failure, including a network error", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValueOnce(jsonResponse(500, { detail: "Internal Server Error" }));
    render(<EarlyAccessForm />);

    await fillValid(user);
    await user.click(screen.getByRole("button", { name: "Join" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(WAITLIST_COPY.failed));

    // The form stays usable; a second try can succeed.
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await user.click(screen.getByRole("button", { name: "Join" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(screen.getByRole("status")).toHaveTextContent(WAITLIST_COPY.failed);

    fetchMock.mockResolvedValueOnce(jsonResponse(202, { status: "accepted" }));
    await user.click(screen.getByRole("button", { name: "Join" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(WAITLIST_COPY.success));
  });
});
