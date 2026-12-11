import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";

import { LoginPage } from "../pages/LoginPage";
import { RegisterPage } from "../pages/RegisterPage";
import { useAuthStore } from "../../../stores/auth.store";
import { useUiStore } from "../../../stores/ui.store";
import { TEST_API_BASE } from "../../../test/mocks/handlers";
import { server } from "../../../test/mocks/server";

describe("Authentication pages", () => {
  beforeEach(() => {
    useAuthStore.getState().resetAuth();
    useUiStore.getState().clearToasts();
  });

  it("validates registration inputs including 15-character password policy and matching confirmation", async () => {
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={["/register"]}>
        <Routes>
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/login" element={<div>Login Destination</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await user.type(screen.getByLabelText(/Full name/i), "Aarav Sharma");
    await user.type(screen.getByLabelText(/Email address/i), "aarav@example.com");
    await user.type(screen.getByLabelText(/^Password/i), "too-short");
    await user.type(screen.getByLabelText(/Confirm password/i), "mismatch");
    await user.click(screen.getByRole("button", { name: /Create account/i }));

    expect(await screen.findByText(/at least 15 characters/i)).toBeInTheDocument();
    expect(screen.getByText(/Passwords do not match/i)).toBeInTheDocument();
  });

  it("submits valid registration and navigates to login with confirmation banner", async () => {
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={["/register"]}>
        <Routes>
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/login" element={<div>Login Destination</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await user.type(screen.getByLabelText(/Full name/i), "Aarav Sharma");
    await user.type(screen.getByLabelText(/Email address/i), "aarav@example.com");
    await user.type(screen.getByLabelText(/^Password/i), "CorrectHorseBattery15");
    await user.type(screen.getByLabelText(/Confirm password/i), "CorrectHorseBattery15");
    await user.click(screen.getByRole("button", { name: /Create account/i }));

    expect(await screen.findByText("Login Destination")).toBeInTheDocument();
    expect(useUiStore.getState().toasts[0]?.title).toMatch(/Account created/i);
  });

  it("authenticates user on login and stores JWT in memory only", async () => {
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/events" element={<div>Customer Events Dashboard</div>} />
          <Route path="/admin" element={<div>Admin Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await user.type(screen.getByLabelText(/Email address/i), "aarav@example.com");
    await user.type(screen.getByLabelText(/^Password/i), "CorrectHorseBattery15");
    await user.click(screen.getByRole("button", { name: /Sign in/i }));

    await waitFor(() => {
      expect(useAuthStore.getState().status).toBe("authenticated");
    });
    expect(useAuthStore.getState().accessToken).toBe("test-jwt-token");
    expect(window.localStorage.length).toBe(0);
    expect(await screen.findByText("Customer Events Dashboard")).toBeInTheDocument();
  });

  it("displays clear backend authentication failure without clearing form silently", async () => {
    const user = userEvent.setup();
    server.use(
      http.post(`${TEST_API_BASE}/auth/login`, () => {
        return HttpResponse.json(
          {
            success: false,
            error: {
              code: "INVALID_CREDENTIALS",
              message: "Invalid email or password.",
              details: [],
            },
          },
          { status: 401 },
        );
      }),
    );

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
        </Routes>
      </MemoryRouter>,
    );

    await user.type(screen.getByLabelText(/Email address/i), "wrong@example.com");
    await user.type(screen.getByLabelText(/^Password/i), "WrongPassword12345");
    await user.click(screen.getByRole("button", { name: /Sign in/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password.");
    expect(useAuthStore.getState().status).toBe("unauthenticated");
  });

  it("redirects administrators to /admin on login and handles registration conflict 409", async () => {
    const user = userEvent.setup();

    const { unmount } = render(
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/admin" element={<div>Admin Console Destination</div>} />
          <Route path="/events" element={<div>Customer Events Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await user.type(screen.getByLabelText(/Email address/i), "admin@evently.local");
    await user.type(screen.getByLabelText(/^Password/i), "AdminStrongPass15");
    await user.click(screen.getByRole("button", { name: /Sign in/i }));
    expect(await screen.findByText("Admin Console Destination")).toBeInTheDocument();
    unmount();

    useAuthStore.getState().resetAuth();
    server.use(
      http.post(`${TEST_API_BASE}/auth/register`, () => {
        return HttpResponse.json(
          {
            success: false,
            error: {
              code: "EMAIL_ALREADY_EXISTS",
              message: "An account with this email already exists.",
              details: [],
            },
          },
          { status: 409 },
        );
      }),
    );

    render(
      <MemoryRouter initialEntries={["/register"]}>
        <Routes>
          <Route path="/register" element={<RegisterPage />} />
        </Routes>
      </MemoryRouter>,
    );

    await user.type(screen.getByLabelText(/Full name/i), "Aarav Sharma");
    await user.type(screen.getByLabelText(/Email address/i), "aarav@example.com");
    await user.type(screen.getByLabelText(/^Password/i), "CorrectHorseBattery15");
    await user.type(screen.getByLabelText(/Confirm password/i), "CorrectHorseBattery15");
    await user.click(screen.getByRole("button", { name: /Create account/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "An account with this email already exists.",
    );
  });

  it("blocks external open-redirect and customer /admin returnTo paths, and handles network failures safely", async () => {
    const user = userEvent.setup();

    const { unmount } = render(
      <MemoryRouter initialEntries={["/login?returnTo=https://evil.example/phish"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/events" element={<div>Safe Customer Events</div>} />
          <Route path="/bookings" element={<div>Safe Bookings</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await user.type(screen.getByLabelText(/Email address/i), "aarav@example.com");
    await user.type(screen.getByLabelText(/^Password/i), "CorrectHorseBattery15");
    await user.click(screen.getByRole("button", { name: /Sign in/i }));

    expect(await screen.findByText("Safe Customer Events")).toBeInTheDocument();
    unmount();

    // Customer trying to redirect to /admin after login lands safely on /events
    useAuthStore.getState().resetAuth();
    const { unmount: unmountAdminReturn } = render(
      <MemoryRouter initialEntries={["/login?returnTo=%2Fadmin%2Fevents"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/events" element={<div>Safe Customer Events</div>} />
          <Route path="/admin/events" element={<div>Restricted Admin</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await user.type(screen.getByLabelText(/Email address/i), "aarav@example.com");
    await user.type(screen.getByLabelText(/^Password/i), "CorrectHorseBattery15");
    await user.click(screen.getByRole("button", { name: /Sign in/i }));

    expect(await screen.findByText("Safe Customer Events")).toBeInTheDocument();
    unmountAdminReturn();

    // Network failure preserves email input and allows clean retry
    useAuthStore.getState().resetAuth();
    server.use(
      http.post(`${TEST_API_BASE}/auth/login`, () => HttpResponse.error()),
    );
    render(
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
        </Routes>
      </MemoryRouter>,
    );

    const emailField = screen.getByLabelText(/Email address/i);
    await user.type(emailField, "aarav@example.com");
    await user.type(screen.getByLabelText(/^Password/i), "CorrectHorseBattery15");
    await user.click(screen.getByRole("button", { name: /Sign in/i }));

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(emailField).toHaveValue("aarav@example.com");
    expect(useAuthStore.getState().status).toBe("unauthenticated");
  });

  it("validates empty LoginPage fields without sending API requests", async () => {
    const user = userEvent.setup();
    let loginCalls = 0;
    server.use(
      http.post(`${TEST_API_BASE}/auth/login`, () => {
        loginCalls += 1;
        return HttpResponse.json({}, { status: 401 });
      }),
    );

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
        </Routes>
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("button", { name: /Sign in/i }));
    expect(await screen.findByText(/Enter a valid email address/i)).toBeInTheDocument();
    expect(loginCalls).toBe(0);
  });

  it("validates empty RegisterPage submit without API calls and prefills LoginPage registeredEmail", async () => {
    const user = userEvent.setup();
    let registerCalls = 0;
    server.use(
      http.post(`${TEST_API_BASE}/auth/register`, () => {
        registerCalls += 1;
        return HttpResponse.json({}, { status: 201 });
      }),
    );

    const { unmount } = render(
      <MemoryRouter initialEntries={["/register"]}>
        <Routes>
          <Route path="/register" element={<RegisterPage />} />
        </Routes>
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("button", { name: /Create account/i }));
    expect(await screen.findByText(/at least 2 characters/i)).toBeInTheDocument();
    expect(registerCalls).toBe(0);
    unmount();

    render(
      <MemoryRouter
        initialEntries={[{ pathname: "/login", state: { registeredEmail: "prefilled@example.com" } }]}
      >
        <Routes>
          <Route path="/login" element={<LoginPage />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByLabelText(/Email address/i)).toHaveValue("prefilled@example.com");
  });
});
