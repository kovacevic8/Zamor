import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { LoginForm } from "./LoginForm";

describe("LoginForm", () => {
  it("shows validation messages and does not submit when fields are empty", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<LoginForm onSubmit={onSubmit} />);

    await user.click(screen.getByRole("button", { name: "Log in" }));

    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByText("Enter your email address.")).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveFocus();
  });

  it("submits a lowercased, trimmed email and the password as typed", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<LoginForm onSubmit={onSubmit} />);

    await user.type(screen.getByLabelText("Email"), " Ana.K@Example.com ");
    await user.type(screen.getByLabelText("Password"), "Correct Horse");
    await user.click(screen.getByRole("button", { name: "Log in" }));

    expect(onSubmit).toHaveBeenCalledWith({ email: "ana.k@example.com", password: "Correct Horse" });
  });

  it("shows the server's message for a failed login", () => {
    render(
      <LoginForm
        onSubmit={vi.fn()}
        submitError={{ code: "invalid_credentials", message: "Email or password is incorrect." }}
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent("Email or password is incorrect.");
  });

  it("marks the button busy while the submit handler is pending", async () => {
    const user = userEvent.setup();
    let release: () => void = () => {};
    const onSubmit = vi.fn(() => new Promise<void>((resolve) => (release = resolve)));
    render(<LoginForm onSubmit={onSubmit} />);

    await user.type(screen.getByLabelText("Email"), "ana@example.com");
    await user.type(screen.getByLabelText("Password"), "correct horse");
    await user.click(screen.getByRole("button", { name: "Log in" }));

    const button = screen.getByRole("button", { name: /log in/i });
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(button).toBeDisabled();

    release();
    await screen.findByRole("button", { name: "Log in" });
    expect(screen.getByRole("button", { name: "Log in" })).not.toHaveAttribute("aria-busy");
  });
});
