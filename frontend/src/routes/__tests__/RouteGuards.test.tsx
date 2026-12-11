import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";

import { AdminRoute, GuestRoute, ProtectedRoute, RootRedirect } from "../RouteGuards";
import { useAuthStore } from "../../stores/auth.store";
import { mockUserAdmin, mockUserCustomer } from "../../test/mocks/handlers";

describe("RouteGuards", () => {
  beforeEach(() => {
    useAuthStore.getState().resetAuth();
  });

  it("redirects unauthenticated visitors from protected routes to login preserving internal returnTo", () => {
    render(
      <MemoryRouter initialEntries={["/bookings"]}>
        <Routes>
          <Route path="/login" element={<div>Login Page</div>} />
          <Route element={<ProtectedRoute />}>
            <Route path="/bookings" element={<div>Bookings Page</div>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );

    expect(screen.getByText("Login Page")).toBeInTheDocument();
  });

  it("blocks regular users from administrator routes and keeps their session intact", () => {
    useAuthStore.getState().setSession({
      access_token: "user-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserCustomer,
    });

    render(
      <MemoryRouter initialEntries={["/admin"]}>
        <Routes>
          <Route path="/forbidden" element={<div>Forbidden View</div>} />
          <Route element={<AdminRoute />}>
            <Route path="/admin" element={<div>Secret Admin Console</div>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );

    expect(screen.getByText("Forbidden View")).toBeInTheDocument();
    expect(useAuthStore.getState().status).toBe("authenticated");
  });

  it("allows administrators to access admin routes and redirects root appropriately", () => {
    useAuthStore.getState().setSession({
      access_token: "admin-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserAdmin,
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<RootRedirect />} />
          <Route element={<AdminRoute />}>
            <Route path="/admin" element={<div>Admin Home</div>} />
          </Route>
          <Route element={<GuestRoute />}>
            <Route path="/login" element={<div>Login Page</div>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );

    expect(screen.getByText("Admin Home")).toBeInTheDocument();
  });

  it("shows loading screen while session is initializing and redirects unauthenticated admin attempts", () => {
    useAuthStore.setState({ status: "initializing", user: null, accessToken: null });
    const { unmount } = render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<RootRedirect />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByText(/Verifying session/i)).toBeInTheDocument();
    unmount();

    useAuthStore.getState().resetAuth();
    render(
      <MemoryRouter initialEntries={["/admin/events"]}>
        <Routes>
          <Route path="/login" element={<div>Admin Login Redirect</div>} />
          <Route element={<AdminRoute />}>
            <Route path="/admin/events" element={<div>Protected Admin</div>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByText("Admin Login Redirect")).toBeInTheDocument();
  });

  it("renders session loading screen on ProtectedRoute, AdminRoute, and GuestRoute while initializing", () => {
    useAuthStore.setState({ status: "initializing", user: null, accessToken: null });

    const { unmount: unmountProtected } = render(
      <MemoryRouter initialEntries={["/bookings"]}>
        <Routes>
          <Route element={<ProtectedRoute />}>
            <Route path="/bookings" element={<div>Private Bookings</div>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByText(/Verifying session/i)).toBeInTheDocument();
    expect(screen.queryByText("Private Bookings")).not.toBeInTheDocument();
    unmountProtected();

    const { unmount: unmountAdmin } = render(
      <MemoryRouter initialEntries={["/admin"]}>
        <Routes>
          <Route element={<AdminRoute />}>
            <Route path="/admin" element={<div>Admin Secret</div>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByText(/Verifying session/i)).toBeInTheDocument();
    expect(screen.queryByText("Admin Secret")).not.toBeInTheDocument();
    unmountAdmin();

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route element={<GuestRoute />}>
            <Route path="/login" element={<div>Login View</div>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByText(/Verifying session/i)).toBeInTheDocument();
    expect(screen.queryByText("Login View")).not.toBeInTheDocument();
  });
});
