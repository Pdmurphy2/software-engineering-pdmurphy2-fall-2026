import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { login, logout, register } from "../api/auth";
import type { UserOut } from "../api/authTypes";
import { AuthBar } from "./AuthBar";

vi.mock("../api/auth", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api/auth")>();
  return { ...actual, login: vi.fn(), register: vi.fn(), logout: vi.fn() };
});

const ACCOUNT: UserOut = { id: "user-1", email: "pat@example.com" };

describe("AuthBar", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("keeps credentials tucked away until the account control opens", () => {
    render(<AuthBar user={null} onAuthChange={() => {}} />);

    const disclosure = screen.getByText("Log in / Register").closest("details");
    expect(disclosure).not.toBeNull();
    expect(disclosure).not.toHaveAttribute("open");

    fireEvent.click(screen.getByText("Log in / Register"));
    expect(disclosure).toHaveAttribute("open");
    expect(screen.getByLabelText("Email")).toBeVisible();
    expect(screen.getByLabelText("Password")).toBeVisible();
  });

  it("registers from the disclosure and closes it after success", async () => {
    vi.mocked(register).mockResolvedValue(ACCOUNT);
    const onAuthChange = vi.fn();
    render(<AuthBar user={null} onAuthChange={onAuthChange} />);

    fireEvent.click(screen.getByText("Log in / Register"));
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: ACCOUNT.email } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "password123" } });
    fireEvent.click(screen.getByRole("button", { name: "Register" }));

    await waitFor(() => expect(onAuthChange).toHaveBeenCalledWith(ACCOUNT));
    expect(register).toHaveBeenCalledWith(ACCOUNT.email, "password123");
    expect(screen.getByText("Log in / Register").closest("details")).not.toHaveAttribute("open");
  });

  it("puts both account actions below the fields and logs in from the same form", async () => {
    vi.mocked(login).mockResolvedValue(ACCOUNT);
    render(<AuthBar user={null} onAuthChange={() => {}} />);

    fireEvent.click(screen.getByText("Log in / Register"));
    const form = screen.getByRole("form", { name: "Account credentials" });
    const buttons = form.querySelectorAll("button");
    expect(Array.from(buttons, (button) => button.textContent)).toEqual(["Log in", "Register"]);
    expect(form.lastElementChild).toContainElement(buttons[0]);
    expect(form.lastElementChild).toContainElement(buttons[1]);

    fireEvent.change(screen.getByLabelText("Email"), { target: { value: ACCOUNT.email } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "short" } });
    fireEvent.click(buttons[0]);

    await waitFor(() => expect(login).toHaveBeenCalledWith(ACCOUNT.email, "short"));
    expect(register).not.toHaveBeenCalled();
  });

  it("requires eight characters for registration", () => {
    render(<AuthBar user={null} onAuthChange={() => {}} />);

    fireEvent.click(screen.getByText("Log in / Register"));
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: ACCOUNT.email } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "short" } });
    fireEvent.click(screen.getByRole("button", { name: "Register" }));

    expect(screen.getByText("Registration password must be at least 8 characters.")).toBeVisible();
    expect(register).not.toHaveBeenCalled();
  });

  it("keeps logout available through the signed-in account control", async () => {
    vi.mocked(logout).mockResolvedValue();
    const onAuthChange = vi.fn();
    render(<AuthBar user={ACCOUNT} onAuthChange={onAuthChange} />);

    fireEvent.click(screen.getByText("Account"));
    expect(screen.getByText("Signed in as pat@example.com")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Log out" }));

    await waitFor(() => expect(onAuthChange).toHaveBeenCalledWith(null));
    expect(screen.getByText("Account").closest("details")).not.toHaveAttribute("open");
  });
});
