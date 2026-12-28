/**
 * Phase 7b AC7b.12 (unit side): signup asks "How will you use Zamor?" (athlete by default),
 * sends `primary_use`, shows the plain adults-only message for `403 adults_only`, and lands a
 * coach / staff or parent / guardian account on the supporter home (`/home`) and an athlete on
 * `/today`, unless an explicit `?next=` was given.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { PRIMARY_USE_ADULTS_ONLY } from "@/lib/auth/copy";
import { homePathFor, isSupporter } from "@/lib/home/landing";
import { runAxe } from "@/test/axe";

const signup = vi.fn();
const login = vi.fn();
const getLegalVersions = vi.fn();
const router = { replace: vi.fn(), push: vi.fn(), refresh: vi.fn() };

vi.mock("@/lib/api/endpoints", () => ({
  signup: (...args: unknown[]) => signup(...args) as unknown,
  login: (...args: unknown[]) => login(...args) as unknown,
  getLegalVersions: () => getLegalVersions() as unknown,
}));
vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/signup",
  useSearchParams: () => new URLSearchParams(),
}));

import { LoginScreen } from "./LoginScreen";
import { SignupScreen } from "./SignupScreen";

async function fillAndSubmit(use: RegExp, dateOfBirth = "1985-04-12") {
  const user = userEvent.setup();
  await user.click(screen.getByRole("radio", { name: use }));
  await user.type(screen.getByLabelText("Name"), "Kim");
  await user.type(screen.getByLabelText("Email"), "kim@example.com");
  await user.type(screen.getByLabelText("Password"), "correct horse battery");
  await user.selectOptions(screen.getByLabelText("Main sport"), "tennis");
  fireEvent.change(screen.getByLabelText("Date of birth"), { target: { value: dateOfBirth } });
  await user.click(screen.getByRole("checkbox", { name: /I agree/ }));
  await user.click(screen.getByRole("button", { name: "Create account" }));
}

describe("How will you use Zamor?", () => {
  beforeEach(() => {
    signup.mockReset();
    login.mockReset();
    router.replace.mockReset();
    getLegalVersions.mockResolvedValue({ terms_version: "3f9c1a0b7d2e", privacy_version: "8b41c0de92aa", is_template: false, signups_open: true });
    window.history.replaceState(null, "", "/signup");
  });

  it("asks the question first, athlete checked by default, and one short line per choice", async () => {
    const { container } = render(<main><SignupScreen /></main>);
    const group = screen.getByRole("group", { name: "How will you use Zamor?" });
    expect(screen.getByRole("radio", { name: /As an athlete/ })).toBeChecked();
    expect(screen.getByRole("radio", { name: /As a coach or staff member/ })).not.toBeChecked();
    expect(screen.getByRole("radio", { name: /As a parent or guardian/ })).not.toBeChecked();
    // The explanatory hint is off the screen (owner 2026-12-03); each choice keeps one short line.
    expect(group).not.toHaveTextContent("This only picks your home screen.");
    expect(group).toHaveTextContent("Log your own training and see your week.");
    expect(group).toHaveTextContent("Approve who sees your child's training.");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("sends primary_use staff and lands a coach on the supporter home", async () => {
    signup.mockResolvedValueOnce({ user: { primary_use: "staff" } });
    render(<SignupScreen />);
    await fillAndSubmit(/As a coach or staff member/);
    expect(signup).toHaveBeenCalledWith(expect.objectContaining({ primary_use: "staff" }));
    expect(router.replace).toHaveBeenCalledWith("/home");
  });

  it("lands a parent or guardian on the supporter home and an athlete on /today", async () => {
    signup.mockResolvedValueOnce({ user: { primary_use: "guardian" } });
    const { unmount } = render(<SignupScreen />);
    await fillAndSubmit(/As a parent or guardian/);
    expect(signup).toHaveBeenCalledWith(expect.objectContaining({ primary_use: "guardian" }));
    expect(router.replace).toHaveBeenLastCalledWith("/home");
    unmount();

    signup.mockResolvedValueOnce({ user: { primary_use: "athlete" } });
    render(<SignupScreen />);
    await fillAndSubmit(/As an athlete/);
    expect(signup).toHaveBeenLastCalledWith(expect.objectContaining({ primary_use: "athlete" }));
    expect(router.replace).toHaveBeenLastCalledWith("/today");
  });

  it("keeps an explicit ?next= over the account's home", async () => {
    window.history.replaceState(null, "", "/signup?next=%2Fshared");
    signup.mockResolvedValueOnce({ user: { primary_use: "staff" } });
    render(<SignupScreen />);
    await fillAndSubmit(/As a coach or staff member/);
    expect(router.replace).toHaveBeenCalledWith("/shared");
  });

  it("shows the plain adults-only message when a minor chooses a supporter account", async () => {
    signup.mockRejectedValueOnce(new ApiError({ status: 403, code: "adults_only", message: "Server wording." }));
    render(<SignupScreen />);
    await fillAndSubmit(/As a parent or guardian/, "2011-04-12");
    expect(await screen.findByText(PRIMARY_USE_ADULTS_ONLY)).toBeInTheDocument();
    expect(screen.queryByText("Server wording.")).toBeNull();
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("logs a supporter in to the supporter home", async () => {
    login.mockResolvedValueOnce({ user: { primary_use: "staff" } });
    const user = userEvent.setup();
    render(<LoginScreen />);
    await user.type(screen.getByLabelText("Email"), "kim@example.com");
    await user.type(screen.getByLabelText("Password"), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "Log in" }));
    expect(router.replace).toHaveBeenCalledWith("/home");
  });

  it("maps primary_use to a home", () => {
    expect(homePathFor("athlete")).toBe("/today");
    expect(homePathFor("staff")).toBe("/home");
    expect(homePathFor("guardian")).toBe("/home");
    expect(homePathFor(undefined)).toBe("/today");
    expect(isSupporter("athlete")).toBe(false);
  });
});
