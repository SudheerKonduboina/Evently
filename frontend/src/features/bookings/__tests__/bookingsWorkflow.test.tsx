import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { BookEventDialog } from "../components/BookEventDialog";
import { BookingDetailsPage } from "../pages/BookingDetailsPage";
import { MyBookingsPage } from "../pages/MyBookingsPage";
import { downloadBookingTicketPdf } from "../services/bookings.service";
import { ToastContainer } from "../../../components/feedback/ToastContainer";
import { useAuthStore } from "../../../stores/auth.store";
import { useUiStore } from "../../../stores/ui.store";
import {
  mockBookingsList,
  mockEventsList,
  mockUserCustomer,
  TEST_API_BASE,
} from "../../../test/mocks/handlers";
import { server } from "../../../test/mocks/server";

describe("Booking workflow, confirmation, cancellation, and PDF ticket download", () => {
  beforeEach(() => {
    useAuthStore.getState().setSession({
      access_token: "user-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserCustomer,
    });
  });

  it("validates integer ticket quantity, computes estimate, and submits booking atomically", async () => {
    const user = userEvent.setup();
    const onBooked = vi.fn();

    server.use(
      http.post(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}/book`, async ({ request }) => {
        const body = (await request.json()) as { tickets: number };
        expect(body.tickets).toBe(3);
        expect(request.headers.get("Idempotency-Key")).toBeTruthy();

        return HttpResponse.json(
          {
            success: true,
            message: "Booking confirmed successfully.",
            data: {
              ...mockBookingsList[0]!,
              id: "99999999-9999-4999-8999-999999999999",
              booking_reference: "BK-20270520-NEW1",
              tickets: 3,
              total_price: "4500.00",
            },
            meta: null,
          },
          { status: 201 },
        );
      }),
    );

    render(
      <MemoryRouter>
        <BookEventDialog
          event={mockEventsList[0]!}
          isOpen
          onClose={vi.fn()}
          onBooked={onBooked}
        />
      </MemoryRouter>,
    );

    const qtyInput = screen.getByLabelText(/Number of tickets/i);
    await user.clear(qtyInput);
    await user.type(qtyInput, "0");
    await user.click(screen.getByRole("button", { name: /Confirm booking/i }));
    expect(await screen.findByText(/at least 1 ticket/i)).toBeInTheDocument();

    await user.clear(qtyInput);
    await user.type(qtyInput, "999");
    await user.click(screen.getByRole("button", { name: /Confirm booking/i }));
    expect(await screen.findByText(/Only 48 seats are currently available/i)).toBeInTheDocument();

    await user.clear(qtyInput);
    await user.type(qtyInput, "4");
    await user.click(screen.getByRole("button", { name: /Decrease ticket quantity/i }));
    await user.click(screen.getByRole("button", { name: /Confirm booking/i }));

    expect(await screen.findByText("Booking confirmed")).toBeInTheDocument();
    expect(screen.getByText("BK-20270520-NEW1")).toBeInTheDocument();
    expect(onBooked).toHaveBeenCalledTimes(1);

    server.use(
      http.get(`${TEST_API_BASE}/bookings/99999999-9999-4999-8999-999999999999/ticket`, () => {
        return new HttpResponse(new Blob(["%PDF"], { type: "application/pdf" }), { status: 200 });
      }),
    );
    await user.click(screen.getByRole("button", { name: /Download PDF ticket/i }));
  });

  it("displays conflict error cleanly when backend rejects insufficient inventory", async () => {
    const user = userEvent.setup();

    server.use(
      http.post(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}/book`, () => {
        return HttpResponse.json(
          {
            success: false,
            error: {
              code: "INSUFFICIENT_SEATS",
              message: "Only 1 seat remains for this event.",
              details: [],
            },
          },
          { status: 409 },
        );
      }),
    );

    render(
      <MemoryRouter>
        <BookEventDialog
          event={mockEventsList[0]!}
          isOpen
          onClose={vi.fn()}
          onBooked={vi.fn()}
        />
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("button", { name: /Confirm booking/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Only 1 seat remains for this event.",
    );
  });

  it("lists user bookings, allows eligible cancellation, and prevents duplicate cancellation", async () => {
    const user = userEvent.setup();

    server.use(
      http.post(`${TEST_API_BASE}/bookings/${mockBookingsList[0]!.id}/cancel`, () => {
        return HttpResponse.json({
          success: true,
          message: "Booking cancelled successfully.",
          data: {
            id: mockBookingsList[0]!.id,
            booking_reference: mockBookingsList[0]!.booking_reference,
            status: "cancelled",
            tickets_restored: 2,
            cancelled_at: "2026-12-11T11:30:00Z",
            can_cancel: false,
            can_download_ticket: false,
          },
          meta: null,
        });
      }),
    );

    render(
      <MemoryRouter initialEntries={["/bookings"]}>
        <Routes>
          <Route path="/bookings" element={<MyBookingsPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("BK-20270520-ABCD")).toBeInTheDocument();
    expect(screen.getByText("BK-20250110-EFGH")).toBeInTheDocument();

    const cancelButtons = screen.getAllByRole("button", { name: /Cancel booking/i });
    expect(cancelButtons).toHaveLength(1);

    await user.click(cancelButtons[0]!);
    expect(screen.getByRole("dialog", { name: /Cancel booking/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Keep booking/i }));
    await user.click(screen.getAllByRole("button", { name: /Cancel booking/i })[0]!);

    await user.click(screen.getByRole("button", { name: /Confirm cancellation/i }));

    await waitFor(() => {
      expect(screen.queryByRole("button", { name: /Cancel booking/i })).not.toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /^Cancelled$/i }));
    await user.click(screen.getByRole("button", { name: /^All$/i }));
  });

  it("downloads PDF ticket binary safely and revokes object URL", async () => {
    const user = userEvent.setup();
    const createObjectUrlSpy = vi
      .spyOn(URL, "createObjectURL")
      .mockReturnValue("blob:http://localhost/ticket-pdf");
    const revokeObjectUrlSpy = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});

    server.use(
      http.get(`${TEST_API_BASE}/bookings/${mockBookingsList[0]!.id}/ticket`, () => {
        return new HttpResponse(new Blob(["%PDF-1.4 mock ticket"], { type: "application/pdf" }), {
          status: 200,
          headers: { "Content-Type": "application/pdf" },
        });
      }),
    );

    render(
      <MemoryRouter initialEntries={["/bookings"]}>
        <Routes>
          <Route path="/bookings" element={<MyBookingsPage />} />
        </Routes>
      </MemoryRouter>,
    );

    const downloadBtn = await screen.findByRole("button", { name: /Download ticket/i });
    await user.click(downloadBtn);

    await waitFor(() => {
      expect(createObjectUrlSpy).toHaveBeenCalledTimes(1);
      expect(revokeObjectUrlSpy).toHaveBeenCalledWith("blob:http://localhost/ticket-pdf");
    });

    await user.click(screen.getByRole("button", { name: /^Confirmed$/i }));
    await user.type(screen.getByLabelText(/Filter displayed bookings/i), "ABCD");
    expect(screen.getByText("BK-20270520-ABCD")).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText(/^Sort$/i), "asc");
    await user.click(screen.getByRole("button", { name: /BK-20270520-ABCD/i }));

    createObjectUrlSpy.mockRestore();
    revokeObjectUrlSpy.mockRestore();
  });

  it("preserves Idempotency-Key and surfaces My Bookings recovery guidance after uncertain network failure", async () => {
    const user = userEvent.setup();
    const observedKeys: Array<string | null> = [];
    let attempt = 0;

    server.use(
      http.post(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}/book`, ({ request }) => {
        attempt += 1;
        observedKeys.push(request.headers.get("Idempotency-Key"));
        if (attempt === 1) {
          return HttpResponse.error();
        }
        return HttpResponse.json(
          {
            success: true,
            message: "Booking confirmed successfully.",
            data: mockBookingsList[0]!,
            meta: null,
          },
          { status: 201 },
        );
      }),
    );

    render(
      <MemoryRouter>
        <BookEventDialog event={mockEventsList[0]!} isOpen onClose={vi.fn()} onBooked={vi.fn()} />
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("button", { name: /Confirm booking/i }));
    expect(await screen.findByText(/Check My Bookings before retrying/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Confirm booking/i }));
    expect(await screen.findByText("Booking confirmed")).toBeInTheDocument();
    expect(observedKeys).toHaveLength(2);
    expect(observedKeys[0]).toBeTruthy();
    expect(observedKeys[1]).toBe(observedKeys[0]);
  });

  it("decodes JSON Blob errors on 409 PDF failure and discards delayed PDF downloads after logout", async () => {
    const user = userEvent.setup();
    useUiStore.getState().clearToasts();
    const createObjectUrlSpy = vi
      .spyOn(URL, "createObjectURL")
      .mockReturnValue("blob:http://localhost/should-not-download");

    server.use(
      http.get(`${TEST_API_BASE}/bookings/${mockBookingsList[0]!.id}/ticket`, () => {
        return HttpResponse.json(
          {
            success: false,
            error: {
              code: "TICKET_NOT_AVAILABLE",
              message: "Ticket PDF is only available for confirmed bookings.",
              details: [],
            },
          },
          { status: 409 },
        );
      }),
    );

    render(
      <MemoryRouter initialEntries={["/bookings"]}>
        <Routes>
          <Route
            path="/bookings"
            element={
              <>
                <MyBookingsPage />
                <ToastContainer />
              </>
            }
          />
        </Routes>
      </MemoryRouter>,
    );

    await user.click(await screen.findByRole("button", { name: /Download ticket/i }));
    expect(
      await screen.findByText("Ticket PDF is only available for confirmed bookings."),
    ).toBeInTheDocument();
    expect(createObjectUrlSpy).not.toHaveBeenCalled();

    // Delayed PDF response arriving after logout must never initiate a download
    let resolvePdf!: () => void;
    const delayedPdf = new Promise<void>((resolve) => {
      resolvePdf = resolve;
    });
    server.use(
      http.get(`${TEST_API_BASE}/bookings/${mockBookingsList[0]!.id}/ticket`, async () => {
        await delayedPdf;
        return new HttpResponse(new Blob(["%PDF-1.4 delayed"], { type: "application/pdf" }), {
          status: 200,
          headers: { "Content-Type": "application/pdf" },
        });
      }),
    );

    const downloadPromise = downloadBookingTicketPdf(
      mockBookingsList[0]!.id,
      mockBookingsList[0]!.booking_reference,
    ).catch(() => undefined);

    useAuthStore.getState().resetAuth();
    resolvePdf();
    await downloadPromise;

    expect(createObjectUrlSpy).not.toHaveBeenCalled();
    createObjectUrlSpy.mockRestore();
  });

  it("handles MyBookingsPage empty/error states, cancel dismissal, duplicate cancel 409, and BookingDetailsPage recovery", async () => {
    const user = userEvent.setup();
    let cancelCalls = 0;

    // 1. Network error -> Retry -> Empty state
    let failOnce = true;
    server.use(
      http.get(`${TEST_API_BASE}/bookings/me`, () => {
        if (failOnce) {
          failOnce = false;
          return HttpResponse.error();
        }
        return HttpResponse.json({
          success: true,
          message: null,
          data: [],
          meta: { page: 1, page_size: 10, total_items: 0, total_pages: 0 },
        });
      }),
    );

    const { unmount } = render(
      <MemoryRouter initialEntries={["/bookings"]}>
        <Routes>
          <Route path="/bookings" element={<MyBookingsPage />} />
          <Route path="/events" element={<div>Explore Events Page</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText(/Could not load bookings/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Try again/i }));
    expect(await screen.findByText(/No bookings yet/i)).toBeInTheDocument();
    unmount();

    // 2. Dismissing cancellation dialog triggers zero API calls; 409 already-cancelled errors safely
    server.use(
      http.get(`${TEST_API_BASE}/bookings/me`, () => {
        return HttpResponse.json({
          success: true,
          message: null,
          data: [
            {
              ...mockBookingsList[0]!,
              event_name: '<script>alert("xss")</script> Safe Title',
            },
          ],
          meta: { page: 1, page_size: 10, total_items: 1, total_pages: 1 },
        });
      }),
      http.post(`${TEST_API_BASE}/bookings/${mockBookingsList[0]!.id}/cancel`, () => {
        cancelCalls += 1;
        return HttpResponse.json(
          {
            success: false,
            error: {
              code: "BOOKING_ALREADY_CANCELLED",
              message: "This booking has already been cancelled.",
              details: [],
            },
          },
          { status: 409 },
        );
      }),
    );

    const { unmount: unmountCancel } = render(
      <MemoryRouter initialEntries={["/bookings"]}>
        <Routes>
          <Route
            path="/bookings"
            element={
              <>
                <MyBookingsPage />
                <ToastContainer />
              </>
            }
          />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText('<script>alert("xss")</script> Safe Title')).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Cancel booking/i }));
    await user.click(screen.getByRole("button", { name: /Keep booking/i }));
    expect(cancelCalls).toBe(0);

    await user.click(screen.getByRole("button", { name: /Cancel booking/i }));
    await user.click(screen.getByRole("button", { name: /Confirm cancellation/i }));
    expect(
      await screen.findByText("This booking has already been cancelled."),
    ).toBeInTheDocument();
    unmountCancel();

    // 3. BookingDetailsPage 404 retry -> valid details + invalid content-type PDF download toast
    let rejectBookingFetch = true;
    server.use(
      http.get(`${TEST_API_BASE}/bookings/${mockBookingsList[0]!.id}`, () => {
        if (rejectBookingFetch) {
          rejectBookingFetch = false;
          return HttpResponse.json(
            {
              success: false,
              error: { code: "BOOKING_NOT_FOUND", message: "Booking not found.", details: [] },
            },
            { status: 404 },
          );
        }
        return HttpResponse.json({
          success: true,
          message: null,
          data: mockBookingsList[0]!,
          meta: null,
        });
      }),
      http.get(`${TEST_API_BASE}/bookings/${mockBookingsList[0]!.id}/ticket`, () => {
        return HttpResponse.json({ unexpected: true }, { status: 200 });
      }),
    );

    render(
      <MemoryRouter initialEntries={[`/bookings/${mockBookingsList[0]!.id}`]}>
        <Routes>
          <Route
            path="/bookings/:bookingId"
            element={
              <>
                <BookingDetailsPage />
                <ToastContainer />
              </>
            }
          />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Booking not found.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Try again/i }));
    expect(await screen.findByText(mockBookingsList[0]!.booking_reference)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Download PDF ticket/i }));
    expect(
      await screen.findByText(/Received an unexpected ticket response format/i),
    ).toBeInTheDocument();
  });

  it("filters and sorts MyBookingsPage, rejects fractional quantities, and shows authoritative price changes", async () => {
    const user = userEvent.setup();
    const seenQueries: string[] = [];

    server.use(
      http.get(`${TEST_API_BASE}/bookings/me`, ({ request }) => {
        const url = new URL(request.url);
        seenQueries.push(url.search);
        return HttpResponse.json({
          success: true,
          message: null,
          data: mockBookingsList,
          meta: { page: 1, page_size: 10, total_items: 1, total_pages: 1 },
        });
      }),
      http.post(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}/book`, () => {
        return HttpResponse.json(
          {
            success: true,
            message: "Booking confirmed.",
            data: {
              ...mockBookingsList[0]!,
              tickets: 2,
              total_price: "3600.00",
            },
            meta: null,
          },
          { status: 201 },
        );
      }),
    );

    const { unmount } = render(
      <MemoryRouter initialEntries={["/bookings"]}>
        <Routes>
          <Route path="/bookings" element={<MyBookingsPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText(mockBookingsList[0]!.booking_reference)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Confirmed$/i }));
    await user.selectOptions(screen.getByLabelText(/^Sort$/i), "asc");
    await user.type(screen.getByLabelText(/Filter displayed bookings/i), "Cloud Native");
    await user.click(screen.getByRole("button", { name: mockBookingsList[0]!.booking_reference }));

    await waitFor(() => {
      expect(seenQueries.some((q) => q.includes("status=confirmed"))).toBe(true);
      expect(seenQueries.some((q) => q.includes("sort_order=asc"))).toBe(true);
    });
    unmount();

    // Fractional quantity validation & authoritative price display in BookEventDialog
    render(
      <MemoryRouter>
        <BookEventDialog event={mockEventsList[0]!} isOpen onClose={vi.fn()} />
      </MemoryRouter>,
    );
    const qtyInput = screen.getByLabelText(/Number of tickets/i);
    await user.clear(qtyInput);
    await user.type(qtyInput, "1.5");
    await user.click(screen.getByRole("button", { name: /Confirm booking/i }));
    expect(await screen.findByText(/whole number of tickets/i)).toBeInTheDocument();

    await user.clear(qtyInput);
    await user.type(qtyInput, "2");
    await user.click(screen.getByRole("button", { name: /Increase ticket quantity/i }));
    await user.click(screen.getByRole("button", { name: /Confirm booking/i }));
    expect(await screen.findByText(/3,600\.00/)).toBeInTheDocument();
  });

  it("rotates Idempotency-Key if quantity changes after uncertain 503 and hides download on cancelled BookingDetailsPage", async () => {
    const user = userEvent.setup();
    const submittedKeys: Array<string | null> = [];
    let attempt = 0;

    server.use(
      http.post(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}/book`, ({ request }) => {
        attempt += 1;
        submittedKeys.push(request.headers.get("Idempotency-Key"));
        if (attempt === 1) {
          return HttpResponse.json(
            {
              success: false,
              error: { code: "DATABASE_UNAVAILABLE", message: "Temporary timeout", details: [] },
            },
            { status: 503 },
          );
        }
        return HttpResponse.json(
          {
            success: true,
            message: "Booked.",
            data: { ...mockBookingsList[0]!, can_download_ticket: true },
            meta: null,
          },
          { status: 201 },
        );
      }),
      http.get(`${TEST_API_BASE}/bookings/${mockBookingsList[0]!.id}/ticket`, () => {
        return HttpResponse.error();
      }),
      http.get(`${TEST_API_BASE}/bookings/${mockBookingsList[0]!.id}`, () => {
        return HttpResponse.json({
          success: true,
          message: null,
          data: {
            ...mockBookingsList[0]!,
            status: "cancelled",
            can_cancel: false,
            can_download_ticket: false,
            cancelled_at: "2026-12-11T10:00:00Z",
          },
          meta: null,
        });
      }),
    );

    const { unmount } = render(
      <MemoryRouter>
        <BookEventDialog event={mockEventsList[0]!} isOpen onClose={vi.fn()} />
        <ToastContainer />
      </MemoryRouter>,
    );

    const qtyInput = screen.getByLabelText(/Number of tickets/i);
    await user.click(screen.getByRole("button", { name: /Confirm booking/i }));
    expect(await screen.findByText(/Open My Bookings/i)).toBeInTheDocument();

    // Changing ticket quantity clears uncertainOutcome and rotates Idempotency-Key
    await user.clear(qtyInput);
    await user.type(qtyInput, "2");
    await user.click(screen.getByRole("button", { name: /Confirm booking/i }));
    expect(await screen.findByText("Reservation completed")).toBeInTheDocument();
    expect(submittedKeys).toHaveLength(2);
    expect(submittedKeys[1]).not.toBe(submittedKeys[0]);

    await user.click(screen.getByRole("button", { name: /Download PDF ticket/i }));
    expect(await screen.findByText(/Ticket download failed/i)).toBeInTheDocument();
    unmount();

    // Cancelled BookingDetailsPage hides Download PDF ticket and shows Cancelled badge
    render(
      <MemoryRouter initialEntries={[`/bookings/${mockBookingsList[0]!.id}`]}>
        <Routes>
          <Route path="/bookings/:bookingId" element={<BookingDetailsPage />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Cancelled")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Download PDF ticket/i })).not.toBeInTheDocument();
  });

  it("hides Download PDF ticket inside BookEventDialog when can_download_ticket is false", async () => {
    const user = userEvent.setup();
    server.use(
      http.post(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}/book`, () => {
        return HttpResponse.json(
          {
            success: true,
            message: "Booked.",
            data: { ...mockBookingsList[0]!, can_download_ticket: false },
            meta: null,
          },
          { status: 201 },
        );
      }),
    );

    render(
      <MemoryRouter>
        <BookEventDialog event={mockEventsList[0]!} isOpen onClose={vi.fn()} />
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("button", { name: /Confirm booking/i }));
    expect(await screen.findByText("Reservation completed")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Download PDF ticket/i })).not.toBeInTheDocument();
  });
});
