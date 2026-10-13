import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { SignupForm } from "./SignupForm";
import { UNDER_13_MESSAGE } from "./SubmitErrorMessage";
import { toSubmitError } from "./submitError";
import { todayIso } from "./validation";
import { toApiError } from "@/lib/api/client";
import { VALIDATION_FALLBACK_MESSAGE } from "@/lib/api/validation";

/** `YYYY-MM-DD` exactly `years` years before today on the device (same month and day). */
function yearsAgo(years: number): string {
  const [year, month, day] = todayIso().split("-");
  return `${String(Number(year) - years)}-${String(month)}-${String(day)}`;
}

async function fillAdultFields(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Name"), "Ana");
  await user.type(screen.getByLabelText("Email"), "ana@example.com");
  await user.type(screen.getByLabelText("Password"), "correct horse battery");
}

describe("SignupForm", () => {
  it("shows validation messages and does not submit when required fields are empty", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<SignupForm onSubmit={onSubmit} />);

    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByText("Enter the name you'd like us to use.")).toBeInTheDocument();
    expect(screen.getByText("Enter your email address.")).toBeInTheDocument();
    expect(screen.getByText("Enter a password.")).toBeInTheDocument();
    expect(screen.getByText("Enter your date of birth.")).toBeInTheDocument();

    const email = screen.getByLabelText("Email");
    expect(email).toHaveAttribute("aria-invalid", "true");
    expect(email).toHaveAccessibleDescription("Enter your email address.");
    // Focus lands on the first invalid field so the error is announced.
    expect(screen.getByLabelText("Name")).toHaveFocus();
  });

  it("rejects passwords shorter than 8 characters and bad emails", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<SignupForm onSubmit={onSubmit} />);

    await user.type(screen.getByLabelText("Email"), "not-an-email");
    await user.type(screen.getByLabelText("Password"), "short");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByText("Enter a valid email address, like name@example.com.")).toBeInTheDocument();
    expect(screen.getByText("Use at least 8 characters.")).toBeInTheDocument();
  });

  it("submits normalized values (lowercased email, trimmed name, device timezone)", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<SignupForm onSubmit={onSubmit} />);

    await user.type(screen.getByLabelText("Name"), "  Ana  ");
    await user.type(screen.getByLabelText("Email"), "Ana.K@Example.com");
    await user.type(screen.getByLabelText("Password"), "correct horse battery");
    fireEvent.change(screen.getByLabelText("Date of birth"), { target: { value: "2010-04-12" } });
    await user.click(screen.getByLabelText("Right"));
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit).toHaveBeenCalledWith({
      email: "ana.k@example.com",
      password: "correct horse battery",
      display_name: "Ana",
      date_of_birth: "2010-04-12",
      primary_sport: "tennis",
      handedness: "right",
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
      units: "metric",
    });
    expect(screen.queryByText("Enter your email address.")).not.toBeInTheDocument();
  });

  it("sends handedness as null when the athlete is not sure", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<SignupForm onSubmit={onSubmit} />);

    await user.type(screen.getByLabelText("Name"), "Ana");
    await user.type(screen.getByLabelText("Email"), "ana@example.com");
    await user.type(screen.getByLabelText("Password"), "correct horse battery");
    fireEvent.change(screen.getByLabelText("Date of birth"), { target: { value: "2005-01-01" } });
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ handedness: null }));
  });

  it("blocks an under-13 date of birth on the device before anything is sent", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<SignupForm onSubmit={onSubmit} />);

    await fillAdultFields(user);
    fireEvent.change(screen.getByLabelText("Date of birth"), { target: { value: yearsAgo(12) } });
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(onSubmit).not.toHaveBeenCalled();
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Not quite yet");
    expect(alert).toHaveTextContent(UNDER_13_MESSAGE);
    expect(screen.getByLabelText("Date of birth")).toHaveFocus();

    // Changing the date clears the block; the 13th birthday itself counts as 13.
    fireEvent.change(screen.getByLabelText("Date of birth"), { target: { value: yearsAgo(13) } });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ date_of_birth: yearsAgo(13) }));
  });

  it("submits when the athlete turned 13 today", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<SignupForm onSubmit={onSubmit} />);

    await fillAdultFields(user);
    fireEvent.change(screen.getByLabelText("Date of birth"), { target: { value: yearsAgo(13) } });
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(screen.queryByText(UNDER_13_MESSAGE)).not.toBeInTheDocument();
  });

  it("keeps the hint that Zamor is for athletes aged 13 and up", () => {
    render(<SignupForm onSubmit={vi.fn()} />);
    expect(screen.getByLabelText("Date of birth")).toHaveAccessibleDescription(
      "Zamor is for athletes aged 13 and up.",
    );
  });

  it("shows the under-13 message when the server rejects the signup", () => {
    render(
      <SignupForm
        onSubmit={vi.fn()}
        submitError={{ code: "signup_under_13", message: "ignored by the client" }}
      />,
    );

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(UNDER_13_MESSAGE);
    expect(alert).not.toHaveTextContent("ignored by the client");
  });

  it("shows the server message and a login link when the email is taken", () => {
    render(
      <SignupForm
        onSubmit={vi.fn()}
        submitError={{ code: "email_taken", message: "An account with this email already exists." }}
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent("An account with this email already exists.");
    expect(screen.getByRole("link", { name: "Log in instead" })).toHaveAttribute("href", "/login");
  });

  it("shows a server validation list as plain field messages, never Pydantic wording", async () => {
    const user = userEvent.setup();
    const submitError = toSubmitError(
      toApiError(422, {
        detail: [
          { loc: ["body", "display_name"], msg: "String should have at most 80 characters", type: "string_too_long" },
          { loc: ["body", "timezone"], msg: "Value error, unknown timezone", type: "value_error" },
        ],
      }),
    );
    render(<SignupForm onSubmit={vi.fn()} submitError={submitError} />);

    expect(screen.getByRole("alert")).toHaveTextContent(VALIDATION_FALLBACK_MESSAGE);
    expect(screen.getByLabelText("Name")).toHaveAccessibleDescription(/Name can be at most 80 characters\./);
    expect(screen.getByLabelText(/^Timezone/)).toHaveAttribute("aria-invalid", "true");
    expect(document.body.textContent).not.toMatch(/String should|Value error|unknown timezone/);

    // Editing the field hides its server message.
    await user.type(screen.getByLabelText("Name"), "A");
    expect(screen.queryByText("Name can be at most 80 characters.")).not.toBeInTheDocument();
  });

  it("links the privacy policy and terms (new tab, announced)", () => {
    render(<SignupForm onSubmit={vi.fn()} />);
    expect(screen.getByRole("link", { name: "privacy policy (opens in a new tab)" })).toHaveAttribute("href", "/privacy");
    expect(screen.getByRole("link", { name: "terms of use (opens in a new tab)" })).toHaveAttribute("href", "/terms");
  });

  it("clears a field's error once the athlete edits it", async () => {
    const user = userEvent.setup();
    render(<SignupForm onSubmit={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(screen.getByText("Enter your email address.")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Email"), "a");
    expect(screen.queryByText("Enter your email address.")).not.toBeInTheDocument();
  });
});
