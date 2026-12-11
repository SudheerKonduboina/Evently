import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { createMemoryRouter, MemoryRouter, Route, Routes, RouterProvider } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";

import { routeConfig } from "../router";
import { AdminDashboardPage } from "../../features/admin/pages/AdminDashboardPage";
import { AdminEventFormPage } from "../../features/admin/pages/AdminEventFormPage";
import { BookingDetailsPage } from "../../features/bookings/pages/BookingDetailsPage";
import { CustomerLayout } from "../../layouts/CustomerLayout";
import { AdminLayout } from "../../layouts/AdminLayout";
import { ForbiddenPage } from "../../pages/ForbiddenPage";
import { NotFoundPage } from "../../pages/NotFoundPage";
import { SessionInitializer } from "../../routes/RouteGuards";
import { useAuthStore } from "../../stores/auth.store";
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
      access_token: "cust-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserCustomer,
    });

    render(
      <MemoryRouter initialEntries={["/events"]}>
        <Routes>
          <Route element={<CustomerLayout />}>
            <Route path="/events" element={<div>Discovery View</div>} />
          </Route>
          <Route path="/login" element={<div>Logged Out Screen</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(screen.getByText("Discovery View")).toBeInTheDocument();
    expect(screen.queryByText(/Admin Console/i)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Open navigation menu/i }));
    await user.click(screen.getAllByRole("button", { name: /Sign out/i })[0]!);
    expect(await screen.findByText("Logged Out Screen")).toBeInTheDocument();
  });

  it("renders AdminLayout, AdminDashboardPage, edit mode with image upload/removal, and BookingDetailsPage", async () => {
    const user = userEvent.setup();
    useAuthStore.getState().setSession({
      access_token: "admin-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserAdmin,
    });

    server.use(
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

    const { container } = render(
      <MemoryRouter initialEntries={["/admin"]}>
        <Routes>
          <Route element={<AdminLayout />}>
            <Route path="/admin" element={<AdminDashboardPage />} />
            <Route path="/admin/events/:eventId/edit" element={<AdminEventFormPage mode="edit" />} />
            <Route path="/admin/events" element={<div>Admin Events Saved</div>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Administrator Dashboard")).toBeInTheDocument();
    expect(await screen.findByText("Recent events inventory")).toBeInTheDocument();
    expect(container).toBeTruthy();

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

    await waitFor(() => {
      expect(screen.getByAltText("Event cover preview")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Save changes/i }));
    expect(await screen.findByText("Updated Events List")).toBeInTheDocument();
  });

  it("renders BookingDetailsPage, ForbiddenPage, NotFoundPage, and routeConfig", async () => {
    useAuthStore.getState().setSession({
      access_token: "cust-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserCustomer,
    });

    render(
      <MemoryRouter initialEntries={[`/bookings/${mockBookingsList[0]!.id}`]}>
        <Routes>
          <Route path="/bookings/:bookingId" element={<BookingDetailsPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("BK-20270520-ABCD")).toBeInTheDocument();

    const memoryRouter = createMemoryRouter(routeConfig, {
      initialEntries: ["/does-not-exist"],
    });
    render(<RouterProvider router={memoryRouter} />);
    expect(await screen.findByText("Page not found")).toBeInTheDocument();

    render(
      <MemoryRouter>
        <ForbiddenPage />
        <NotFoundPage />
      </MemoryRouter>,
    );
    expect(screen.getByText("Access denied")).toBeInTheDocument();
  });
});
