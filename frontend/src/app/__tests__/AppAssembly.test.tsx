import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { createMemoryRouter, MemoryRouter, Route, Routes, RouterProvider } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../App";
import { routeConfig } from "../router";
import { fetchCurrentUser } from "../../features/auth/services/auth.service";
import { AdminDashboardPage } from "../../features/admin/pages/AdminDashboardPage";
import { AdminEventFormPage } from "../../features/admin/pages/AdminEventFormPage";
import { BookingDetailsPage } from "../../features/bookings/pages/BookingDetailsPage";
import { AppErrorBoundary } from "../../components/feedback/AppErrorBoundary";
import { CustomerLayout } from "../../layouts/CustomerLayout";
import { AdminLayout } from "../../layouts/AdminLayout";
import { ForbiddenPage } from "../../pages/ForbiddenPage";
import { NotFoundPage } from "../../pages/NotFoundPage";
import { SessionInitializer } from "../../routes/RouteGuards";
import { useAuthStore } from "../../stores/auth.store";
import { useUiStore } from "../../stores/ui.store";
import {
  mockBookingsList,
  mockEventsList,
  mockUserAdmin,
  mockUserCustomer,
  TEST_API_BASE,
} from "../../test/mocks/handlers";
import { server } from "../../test/mocks/server";

describe("Application assembly, layouts, secondary pages, and image upload", () => {
  beforeEach(() => {
    useAuthStore.getState().resetAuth();
  });

  it("recovers from session recovery-error when user retries", async () => {
    const user = userEvent.setup();
    let calls = 0;

    server.use(
      http.post(`${TEST_API_BASE}/auth/refresh`, () => {
        calls += 1;
        if (calls === 1) {
          return HttpResponse.json(
            {
              success: false,
              error: { code: "SERVICE_UNAVAILABLE", message: "Backend offline", details: [] },
            },
            { status: 503 },
          );
        }
        return HttpResponse.json({
          success: true,
          message: null,
          data: {
            access_token: "recovered-jwt",
            token_type: "bearer",
            expires_in: 900,
            user: mockUserCustomer,
          },
          meta: null,
        });
      }),
    );

    render(
      <SessionInitializer>
        <div>App Mounted Content</div>
      </SessionInitializer>,
    );

    expect(await screen.findByText("Unable to verify session")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Try again/i }));
    expect(await screen.findByText("App Mounted Content")).toBeInTheDocument();
  });

  it("renders CustomerLayout navigation, Admin Console visibility only for admins, and logout", async () => {
    const user = userEvent.setup();
    useAuthStore.getState().setSession({
      access_token: "admin-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserAdmin,
    });

    render(
      <MemoryRouter initialEntries={["/events"]}>
        <Routes>
          <Route element={<CustomerLayout />}>
            <Route path="/events" element={<div>Discovery View</div>} />
            <Route path="/bookings" element={<div>Bookings View</div>} />
            <Route path="/admin" element={<div>Admin View</div>} />
          </Route>
          <Route path="/login" element={<div>Logged Out Screen</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(screen.getByText("Discovery View")).toBeInTheDocument();
    expect(screen.getByText(/Admin Console/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Open navigation menu/i }));
    await user.click(screen.getAllByRole("link", { name: /My Bookings/i })[1]!);
    await user.click(screen.getByRole("button", { name: /Open navigation menu/i }));
    await user.click(screen.getAllByRole("link", { name: /Admin Console/i })[1]!);
    await user.click(screen.getByRole("button", { name: /Open navigation menu/i }));
    await user.click(screen.getAllByRole("button", { name: /Sign out/i })[1]!);
    expect(await screen.findByText("Logged Out Screen")).toBeInTheDocument();
  });

  it("renders AdminLayout, AdminDashboardPage with retry, edit mode with image upload/removal, and BookingDetailsPage", async () => {
    const user = userEvent.setup();
    useAuthStore.getState().setSession({
      access_token: "admin-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserAdmin,
    });

    let dashboardCalls = 0;
    server.use(
      http.get(`${TEST_API_BASE}/admin/events`, () => {
        dashboardCalls += 1;
        if (dashboardCalls === 1) {
          return HttpResponse.json(
            { success: false, error: { code: "ERR", message: "Temp admin error", details: [] } },
            { status: 503 },
          );
        }
        return HttpResponse.json({
          success: true,
          message: null,
          data: mockEventsList,
          meta: { page: 1, page_size: 12, total_items: mockEventsList.length, total_pages: 1 },
        });
      }),
      http.post(`${TEST_API_BASE}/uploads/event-images`, () => {
        return HttpResponse.json(
          {
            success: true,
            message: "Uploaded",
            data: {
              media_id: "66666666-6666-4666-8666-666666666666",
              image_url: "/api/media/events/66666666-6666-4666-8666-666666666666/cover",
              thumbnail_url: "/api/media/events/66666666-6666-4666-8666-666666666666/thumbnail",
              width: 1200,
              height: 675,
              content_type: "image/webp",
              size_bytes: 24500,
            },
            meta: null,
          },
          { status: 201 },
        );
      }),
      http.delete(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}/image`, () => {
        return HttpResponse.json({
          success: true,
          message: "Removed",
          data: { ...mockEventsList[0]!, media_id: null, image_url: null, thumbnail_url: null },
          meta: null,
        });
      }),
      http.put(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}`, async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        expect(body).not.toHaveProperty("seats_available");
        return HttpResponse.json({
          success: true,
          message: "Updated",
          data: mockEventsList[0],
          meta: null,
        });
      }),
    );

    const { container, unmount } = render(
      <MemoryRouter initialEntries={["/admin"]}>
        <Routes>
          <Route element={<AdminLayout />}>
            <Route path="/admin" element={<AdminDashboardPage />} />
            <Route path="/admin/events/:eventId/edit" element={<AdminEventFormPage mode="edit" />} />
            <Route path="/admin/events" element={<div>Admin Events Saved</div>} />
            <Route path="/admin/events/new" element={<div>New Event View</div>} />
            <Route path="/admin/verify" element={<div>Verify View</div>} />
          </Route>
          <Route path="/events" element={<div>Customer View</div>} />
          <Route path="/login" element={<div>Admin Logged Out</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Temp admin error")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Try again/i }));
    expect(await screen.findByText("Administrator Dashboard")).toBeInTheDocument();
    expect(await screen.findByText("Recent events inventory")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Open admin menu/i }));
    await user.click(screen.getAllByRole("link", { name: /Manage Events/i })[1]!);
    await user.click(screen.getByRole("button", { name: /Open admin menu/i }));
    await user.click(screen.getAllByRole("link", { name: /Create Event/i })[1]!);
    await user.click(screen.getByRole("button", { name: /Open admin menu/i }));
    await user.click(screen.getAllByRole("link", { name: /Verify QR Tickets/i })[1]!);
    await user.click(screen.getByRole("button", { name: /Open admin menu/i }));
    await user.click(screen.getAllByRole("link", { name: /Dashboard/i })[1]!);
    await user.click(screen.getByRole("button", { name: /Open admin menu/i }));
    await user.click(screen.getAllByRole("button", { name: /Sign out/i })[0]!);
    expect(await screen.findByText("Admin Logged Out")).toBeInTheDocument();
    expect(container).toBeTruthy();
    unmount();

    useAuthStore.getState().setSession({
      access_token: "admin-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserAdmin,
    });

    render(
      <MemoryRouter initialEntries={[`/admin/events/${mockEventsList[0]!.id}/edit`]}>
        <Routes>
          <Route path="/admin/events/:eventId/edit" element={<AdminEventFormPage mode="edit" />} />
          <Route path="/admin/events" element={<div>Updated Events List</div>} />
        </Routes>
      </MemoryRouter>,
    );

    const nameField = await screen.findByDisplayValue("Cloud Native Summit India");
    expect(nameField).toBeInTheDocument();

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const validFile = new File(["fake-png"], "cover.png", { type: "image/png" });
    await user.upload(fileInput, validFile);

    const saveButton = screen.getByRole("button", { name: /Save changes/i });
    await waitFor(() => {
      expect(screen.getByAltText("Event cover preview")).toBeInTheDocument();
      expect(saveButton).toBeEnabled();
    });

    await user.click(screen.getByRole("button", { name: /^Remove$/i }));
    await user.click(saveButton);
    expect(await screen.findByText("Updated Events List")).toBeInTheDocument();
  });

  it("renders BookingDetailsPage with PDF download, App shell, fetchCurrentUser, ForbiddenPage, and NotFoundPage", async () => {
    const user = userEvent.setup();
    useAuthStore.getState().setSession({
      access_token: "cust-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserCustomer,
    });

    const currentUser = await fetchCurrentUser();
    expect(currentUser.email).toBe(mockUserCustomer.email);

    server.use(
      http.get(`${TEST_API_BASE}/bookings/${mockBookingsList[0]!.id}/ticket`, () => {
        return new HttpResponse(new Blob(["%PDF"], { type: "application/pdf" }), {
          status: 200,
        });
      }),
    );

    const { unmount } = render(
      <MemoryRouter initialEntries={[`/bookings/${mockBookingsList[0]!.id}`]}>
        <Routes>
          <Route path="/bookings/:bookingId" element={<BookingDetailsPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("BK-20270520-ABCD")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Download PDF ticket/i }));
    unmount();

    const missingBookingRender = render(
      <MemoryRouter initialEntries={["/bookings/00000000-0000-0000-0000-000000000000"]}>
        <Routes>
          <Route path="/bookings/:bookingId" element={<BookingDetailsPage />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Booking not found.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Try again/i }));
    missingBookingRender.unmount();

    const appRender = render(<App />);
    expect(await screen.findByText(/Explore upcoming events/i)).toBeInTheDocument();
    appRender.unmount();

    const memoryRouter = createMemoryRouter(routeConfig, {
      initialEntries: ["/does-not-exist"],
    });
    const notFoundRender = render(<RouterProvider router={memoryRouter} />);
    expect(await screen.findByText("Page not found")).toBeInTheDocument();
    notFoundRender.unmount();

    render(
      <MemoryRouter>
        <ForbiddenPage />
        <NotFoundPage />
      </MemoryRouter>,
    );
    expect(screen.getByText("Access denied")).toBeInTheDocument();
  });

  it("supports OfflineBanner transitions, Try Again boundary recovery, and clears UI toasts on logout", async () => {
    const user = userEvent.setup();
    useAuthStore.getState().setSession({
      access_token: "cust-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserCustomer,
    });
    useUiStore.getState().addToast({ kind: "error", title: "Previous session warning" });

    // Trigger logout and ensure private toasts and persistent storage remain clean
    await useAuthStore.getState().logout();
    expect(useUiStore.getState().toasts).toHaveLength(0);
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);

    // Trigger AppErrorBoundary Try Again without forced window reload
    let shouldThrow = true;
    function FlakyView() {
      if (shouldThrow) {
        throw new Error("Rendered crash");
      }
      return <div>Recovered view content</div>;
    }
    const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    render(
      <AppErrorBoundary>
        <FlakyView />
      </AppErrorBoundary>,
    );
    expect(await screen.findByText(/Something went wrong/i)).toBeInTheDocument();
    shouldThrow = false;
    await user.click(screen.getByRole("button", { name: /Try Again/i }));
    expect(await screen.findByText("Recovered view content")).toBeInTheDocument();
    consoleSpy.mockRestore();

    // Verify browser offline banner inside App
    const originalOnLine = navigator.onLine;
    Object.defineProperty(window.navigator, "onLine", { value: true, configurable: true });
    render(<App />);
    act(() => {
      Object.defineProperty(window.navigator, "onLine", { value: false, configurable: true });
      window.dispatchEvent(new Event("offline"));
    });
    expect(await screen.findByText(/Connection unavailable/i)).toBeInTheDocument();
    act(() => {
      Object.defineProperty(window.navigator, "onLine", { value: true, configurable: true });
      window.dispatchEvent(new Event("online"));
    });
    await waitFor(() => {
      expect(screen.queryByText(/Connection unavailable/i)).not.toBeInTheDocument();
    });
    Object.defineProperty(window.navigator, "onLine", {
      value: originalOnLine,
      configurable: true,
    });
  });

  it("toggles CustomerLayout mobile navigation drawer for admins and renders admin link on ForbiddenPage", async () => {
    const user = userEvent.setup();
    useAuthStore.getState().setSession({
      access_token: "admin-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserAdmin,
    });

    const { unmount } = render(
      <MemoryRouter initialEntries={["/events"]}>
        <Routes>
          <Route element={<CustomerLayout />}>
            <Route path="/events" element={<div>Events Outlet</div>} />
            <Route path="/bookings" element={<div>Bookings Outlet</div>} />
          </Route>
          <Route path="/admin" element={<div>Admin Outlet</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("button", { name: /Open navigation menu/i }));
    expect(screen.getByRole("navigation", { name: /Mobile navigation/i })).toBeInTheDocument();
    await user.click(screen.getAllByRole("link", { name: /Admin Console/i })[1]!);
    expect(await screen.findByText("Admin Outlet")).toBeInTheDocument();
    unmount();

    render(
      <MemoryRouter initialEntries={["/forbidden"]}>
        <Routes>
          <Route path="/forbidden" element={<ForbiddenPage />} />
          <Route path="/admin" element={<div>Admin Home</div>} />
        </Routes>
      </MemoryRouter>,
    );
    await user.click(screen.getByRole("link", { name: /Return to your dashboard/i }));
    expect(await screen.findByText("Admin Home")).toBeInTheDocument();
  });
});
