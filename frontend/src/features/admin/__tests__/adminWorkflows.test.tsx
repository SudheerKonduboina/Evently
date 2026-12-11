import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";

import { AdminEventFormPage } from "../pages/AdminEventFormPage";
import { AdminEventsPage } from "../pages/AdminEventsPage";
import { AdminVerifyTicketPage } from "../pages/AdminVerifyTicketPage";
import { useAuthStore } from "../../../stores/auth.store";
import { mockEventsList, mockUserAdmin, TEST_API_BASE } from "../../../test/mocks/handlers";
import { server } from "../../../test/mocks/server";

describe("Administrator event management and QR verification", () => {
  beforeEach(() => {
    useAuthStore.getState().setSession({
      access_token: "admin-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserAdmin,
    });
  });

  it("renders admin events table, supports adding seats, and handles delete conflict 409", async () => {
    const user = userEvent.setup();

    server.use(
      http.post(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}/add-seats`, async ({ request }) => {
        const body = (await request.json()) as { seats: number };
        expect(body.seats).toBe(20);
        return HttpResponse.json({
          success: true,
          message: "20 seats added successfully.",
          data: {
            event_id: mockEventsList[0]!.id,
            seats_added: 20,
            total_capacity: 220,
            seats_available: 68,
          },
          meta: null,
        });
      }),
      http.delete(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}`, () => {
        return HttpResponse.json(
          {
            success: false,
            error: {
              code: "EVENT_HAS_ACTIVE_BOOKINGS",
              message: "Cannot delete an event with confirmed bookings.",
              details: [],
            },
          },
          { status: 409 },
        );
      }),
    );

    render(
      <MemoryRouter initialEntries={["/admin/events"]}>
        <Routes>
          <Route path="/admin/events" element={<AdminEventsPage />} />
        </Routes>
      </MemoryRouter>,
    );

    const matches = await screen.findAllByText("Cloud Native Summit India");
    expect(matches.length).toBeGreaterThanOrEqual(1);

    const addSeatsButtons = screen.getAllByRole("button", { name: /Add seats/i });
    await user.click(addSeatsButtons[0]!);

    const seatsInput = screen.getByLabelText(/Additional seats/i);
    await user.clear(seatsInput);
    await user.type(seatsInput, "0");
    await user.click(screen.getByRole("button", { name: /Confirm add seats/i }));
    expect(await screen.findByText(/whole number of at least 1 seat/i)).toBeInTheDocument();

    await user.clear(seatsInput);
    await user.type(seatsInput, "20");
    await user.click(screen.getByRole("button", { name: /Confirm add seats/i }));

    const updatedSeats = await screen.findAllByText(/68 \/ 220/);
    expect(updatedSeats.length).toBeGreaterThanOrEqual(1);

    await user.type(screen.getByLabelText(/Filter loaded events/i), "Cloud");
    const deleteButtons = screen.getAllByRole("button", { name: /Delete/i });
    await user.click(deleteButtons[0]!);
    await user.click(screen.getByRole("button", { name: /Confirm delete/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Cannot delete an event with confirmed bookings.",
    );
    await user.click(screen.getByRole("button", { name: /^Cancel$/i }));

    // Trigger mobile card buttons (second instance of Add seats / Delete in DOM)
    await user.click(screen.getAllByRole("button", { name: /Add seats/i })[1]!);
    await user.click(screen.getByRole("button", { name: /^Cancel$/i }));
    await user.click(screen.getAllByRole("button", { name: /Delete/i })[1]!);
    await user.click(screen.getByRole("button", { name: /^Cancel$/i }));
  });

  it("creates a new event and surfaces duplicate event code conflict", async () => {
    const user = userEvent.setup();

    server.use(
      http.post(`${TEST_API_BASE}/events`, async ({ request }) => {
        const body = (await request.json()) as { event_code: string };
        if (body.event_code.toUpperCase() === "DUP-101") {
          return HttpResponse.json(
            {
              success: false,
              error: {
                code: "DUPLICATE_EVENT_CODE",
                message: "Event code DUP-101 already exists.",
                details: [],
              },
            },
            { status: 409 },
          );
        }
        return HttpResponse.json(
          {
            success: true,
            message: "Event created successfully.",
            data: mockEventsList[0],
            meta: null,
          },
          { status: 201 },
        );
      }),
    );

    render(
      <MemoryRouter initialEntries={["/admin/events/new"]}>
        <Routes>
          <Route path="/admin/events/new" element={<AdminEventFormPage mode="create" />} />
          <Route path="/admin/events" element={<div>Admin Events List</div>} />
        </Routes>
      </MemoryRouter>,
    );

    const formBtn = screen.getByRole("button", { name: /Create event/i });
    await user.click(formBtn);
    expect(await screen.findByRole("alert")).toHaveTextContent(/Complete all required event fields/i);

    await user.type(screen.getByLabelText(/Event code/i), "DUP-101");
    await user.type(screen.getByLabelText(/Event name/i), "Architecture Expo");
    await user.type(screen.getByLabelText(/Venue/i), "Chennai Trade Centre");
    await user.selectOptions(screen.getByLabelText(/Category/i), "conference");
    await user.type(screen.getByLabelText(/Date & time/i), "2027-07-10T10:30");
    await user.clear(screen.getByLabelText(/Ticket price/i));
    await user.type(screen.getByLabelText(/Ticket price/i), "1200");
    await user.clear(screen.getByLabelText(/Initial seats/i));
    await user.type(screen.getByLabelText(/Initial seats/i), "150");
    await user.type(screen.getByLabelText(/Description/i), "Architecture summit description");

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const badMime = new File(["exec"], "payload.txt", { type: "text/plain" });
    await user.upload(fileInput, badMime);

    await user.click(formBtn);
    expect(await screen.findByRole("alert")).toHaveTextContent("Event code DUP-101 already exists.");

    await user.clear(screen.getByLabelText(/Event code/i));
    await user.type(screen.getByLabelText(/Event code/i), "NEW-202");
    await user.click(screen.getByRole("button", { name: /Create event/i }));

    expect(await screen.findByText("Admin Events List")).toBeInTheDocument();
  });

  it("verifies signed QR ticket tokens and displays authoritative result", async () => {
    const user = userEvent.setup();

    server.use(
      http.post(`${TEST_API_BASE}/tickets/verify`, async ({ request }) => {
        const body = (await request.json()) as { token: string };
        if (body.token === "bad-token") {
          return HttpResponse.json({
            success: true,
            message: null,
            data: {
              is_valid: false,
              verification_status: "invalid_signature",
              booking_reference: null,
              event_name: null,
              ticket_quantity: null,
              event_datetime: null,
              verified_at: "2026-12-11T12:00:00Z",
              message: "Invalid or tampered QR ticket signature.",
            },
            meta: null,
          });
        }
        return HttpResponse.json({
          success: true,
          message: null,
          data: {
            is_valid: true,
            verification_status: "valid",
            booking_reference: "BK-20270520-ABCD",
            event_name: "Cloud Native Summit India",
            ticket_quantity: 2,
            event_datetime: "2027-05-20T04:30:00Z",
            verified_at: "2026-12-11T12:00:00Z",
            message: "Ticket is authentic and booking is confirmed.",
          },
          meta: null,
        });
      }),
    );

    render(
      <MemoryRouter>
        <AdminVerifyTicketPage />
      </MemoryRouter>,
    );

    const tokenInput = screen.getByLabelText(/QR ticket token/i);
    await user.click(screen.getByRole("button", { name: /Verify ticket/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Paste or scan a QR ticket token/i);

    await user.type(tokenInput, "valid-hmac-token");
    await user.click(screen.getByRole("button", { name: /Verify ticket/i }));

    await waitFor(() => {
      expect(screen.getByText(/Valid ticket/i)).toBeInTheDocument();
    });
    expect(screen.getByText("BK-20270520-ABCD")).toBeInTheDocument();

    await user.clear(tokenInput);
    await user.type(tokenInput, "bad-token");
    await user.click(screen.getByRole("button", { name: /Verify ticket/i }));

    expect(await screen.findByText(/Invalid or tampered QR ticket signature/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Clear/i }));
    expect(tokenInput).toHaveValue("");
    expect(screen.queryByText(/Invalid or tampered QR ticket signature/i)).not.toBeInTheDocument();
  });

  it("auto-verifies signed QR token from URL query param on mount", async () => {
    const user = userEvent.setup();
    server.use(
      http.post(`${TEST_API_BASE}/tickets/verify`, async ({ request }) => {
        const body = (await request.json()) as { token: string };
        expect(body.token).toContain("v1.auto.sig");
        return HttpResponse.json({
          success: true,
          message: null,
          data: {
            is_valid: true,
            verification_status: "confirmed",
            booking_reference: "BK-AUTO-9999",
            event_name: "Cloud Native Summit India",
            ticket_quantity: 2,
            event_datetime: "2027-05-20T04:30:00Z",
            verified_at: "2026-12-11T12:00:00Z",
            message: null,
          },
          meta: null,
        });
      }),
    );

    render(
      <MemoryRouter initialEntries={["/admin/verify?token=v1.auto.sig"]}>
        <Routes>
          <Route path="/admin/verify" element={<AdminVerifyTicketPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText(/Valid ticket/i)).toBeInTheDocument();
    expect(screen.getByText("BK-AUTO-9999")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Clear/i }));
    expect(screen.queryByText("BK-AUTO-9999")).not.toBeInTheDocument();
  });

  it("validates oversized images, negative price/seats, and edit load failure recovery on AdminEventFormPage", async () => {
    const user = userEvent.setup();

    server.use(
      http.get(`${TEST_API_BASE}/events/missing-evt`, () => {
        return HttpResponse.json(
          {
            success: false,
            error: { code: "EVENT_NOT_FOUND", message: "The requested event was not found.", details: [] },
          },
          { status: 404 },
        );
      }),
    );

    const { unmount } = render(
      <MemoryRouter initialEntries={["/admin/events/missing-evt/edit"]}>
        <Routes>
          <Route path="/admin/events/:eventId/edit" element={<AdminEventFormPage mode="edit" />} />
          <Route path="/admin/events" element={<div>Admin Events Back</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText(/The requested event was not found\./i)).toBeInTheDocument();
    unmount();

    render(
      <MemoryRouter initialEntries={["/admin/events/new"]}>
        <Routes>
          <Route path="/admin/events/new" element={<AdminEventFormPage mode="create" />} />
        </Routes>
      </MemoryRouter>,
    );

    // Oversized image (>5 MB) is blocked client-side before upload
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const oversized = new File([new Uint8Array(6 * 1024 * 1024)], "huge.png", {
      type: "image/png",
    });
    await user.upload(fileInput, oversized);
    expect(await screen.findByRole("alert")).toHaveTextContent(/must not exceed 5 MB/i);

    // Negative price validation
    await user.type(screen.getByLabelText(/Event code/i), "NEG-01");
    await user.type(screen.getByLabelText(/Event name/i), "Negative Test");
    await user.type(screen.getByLabelText(/Venue/i), "Arena");
    await user.type(screen.getByLabelText(/Date & time/i), "2027-07-10T10:30");
    await user.clear(screen.getByLabelText(/Ticket price/i));
    await user.type(screen.getByLabelText(/Ticket price/i), "-50");
    await user.click(screen.getByRole("button", { name: /Create event/i }));
    expect(
      await screen.findByText(/Ticket price must be zero or positive/i),
    ).toBeInTheDocument();

    // Negative seats validation
    await user.clear(screen.getByLabelText(/Ticket price/i));
    await user.type(screen.getByLabelText(/Ticket price/i), "100");
    await user.clear(screen.getByLabelText(/Initial seats/i));
    await user.type(screen.getByLabelText(/Initial seats/i), "-5");
    await user.click(screen.getByRole("button", { name: /Create event/i }));
    expect(
      await screen.findByText(/Initial seats must be a non-negative whole number/i),
    ).toBeInTheDocument();
  });

  it("handles AdminEventsPage failure retry, empty state, and 204 event deletion", async () => {
    const user = userEvent.setup();
    let failInitial = true;

    server.use(
      http.get(`${TEST_API_BASE}/admin/events`, () => {
        if (failInitial) {
          failInitial = false;
          return HttpResponse.error();
        }
        return HttpResponse.json({
          success: true,
          message: null,
          data: [mockEventsList[0]!],
          meta: { page: 1, page_size: 20, total_items: 1, total_pages: 1 },
        });
      }),
      http.delete(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}`, () => {
        return new HttpResponse(null, { status: 204 });
      }),
    );

    render(
      <MemoryRouter initialEntries={["/admin/events"]}>
        <Routes>
          <Route path="/admin/events" element={<AdminEventsPage />} />
          <Route path="/admin/events/new" element={<div>New Event View</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText(/Could not load admin events/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Try again/i }));
    expect((await screen.findAllByText("Cloud Native Summit India")).length).toBeGreaterThanOrEqual(
      1,
    );

    await user.click(screen.getAllByRole("button", { name: /^Delete$/i })[0]!);
    await user.click(screen.getByRole("button", { name: /Confirm delete/i }));
    expect(await screen.findByText(/No events found/i)).toBeInTheDocument();
  });

  it("handles cancelled QR verification result with partial metadata and HTTP verification failures", async () => {
    const user = userEvent.setup();
    let failVerify = true;

    server.use(
      http.post(`${TEST_API_BASE}/tickets/verify`, () => {
        if (failVerify) {
          failVerify = false;
          return HttpResponse.error();
        }
        return HttpResponse.json({
          success: true,
          message: null,
          data: {
            is_valid: false,
            verification_status: "cancelled",
            booking_reference: "BK-CANCEL-777",
            event_name: null,
            ticket_quantity: null,
            event_datetime: null,
            verified_at: "2026-12-11T12:00:00Z",
            message: "Booking has been cancelled.",
          },
          meta: null,
        });
      }),
    );

    render(
      <MemoryRouter>
        <AdminVerifyTicketPage />
      </MemoryRouter>,
    );

    await user.type(screen.getByLabelText(/QR ticket token/i), "cancelled-qr-token");
    await user.click(screen.getByRole("button", { name: /Verify ticket/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Unable to reach the server/i);

    await user.click(screen.getByRole("button", { name: /Verify ticket/i }));
    expect(await screen.findByText("Ticket verification failed")).toBeInTheDocument();
    expect(screen.getByText("BK-CANCEL-777")).toBeInTheDocument();
    expect(screen.getByText("Booking has been cancelled.")).toBeInTheDocument();
  });

  it("preserves existing image if DELETE /api/events/:id/image fails in edit mode", async () => {
    const user = userEvent.setup();
    server.use(
      http.get(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}`, () => {
        return HttpResponse.json({
          success: true,
          message: null,
          data: {
            ...mockEventsList[0]!,
            media_id: "media-existing-1",
            image_url: "/api/media/events/media-existing-1/cover",
          },
          meta: null,
        });
      }),
      http.delete(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}/image`, () => {
        return HttpResponse.json(
          {
            success: false,
            error: { code: "INTERNAL_ERROR", message: "Could not detach image.", details: [] },
          },
          { status: 500 },
        );
      }),
    );

    render(
      <MemoryRouter initialEntries={[`/admin/events/${mockEventsList[0]!.id}/edit`]}>
        <Routes>
          <Route path="/admin/events/:eventId/edit" element={<AdminEventFormPage mode="edit" />} />
        </Routes>
      </MemoryRouter>,
    );

    await user.click(await screen.findByRole("button", { name: /^Remove$/i }));
    expect(await screen.findByText("Could not detach image.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Remove$/i })).toBeInTheDocument();
  });
});
