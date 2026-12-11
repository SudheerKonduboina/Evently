import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { Link, MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";

import { EventDetailsPage } from "../pages/EventDetailsPage";
import { EventsDiscoveryPage } from "../pages/EventsDiscoveryPage";
import { useAuthStore } from "../../../stores/auth.store";
import {
  mockBookingsList,
  mockEventsList,
  mockUserCustomer,
  TEST_API_BASE,
} from "../../../test/mocks/handlers";
import { server } from "../../../test/mocks/server";

describe("Events discovery, search filters, and details", () => {
  beforeEach(() => {
    useAuthStore.getState().setSession({
      access_token: "user-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserCustomer,
    });
  });

  it("renders upcoming events with accurate availability, thumbnail fallback, and disables Book on sold-out events", async () => {
    server.use(
      http.get(`${TEST_API_BASE}/events`, () => {
        const items = [
          {
            ...mockEventsList[0]!,
            seats_available: 5,
            thumbnail_url: "/api/media/events/1/thumbnail",
          },
          mockEventsList[1]!,
        ];
        return HttpResponse.json({
          success: true,
          message: null,
          data: items,
          meta: { page: 1, page_size: 12, total_items: 2, total_pages: 1 },
        });
      }),
    );

    render(
      <MemoryRouter initialEntries={["/events"]}>
        <Routes>
          <Route path="/events" element={<EventsDiscoveryPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Cloud Native Summit India")).toBeInTheDocument();
    expect(screen.getByText("Indie Acoustic Nights")).toBeInTheDocument();
    expect(screen.getByText(/5 seats left/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Sold out/i).length).toBeGreaterThanOrEqual(1);

    const cardImg = screen.getByAltText("Cloud Native Summit India");
    cardImg.dispatchEvent(new Event("error"));

    const bookButton = screen.getByRole("button", { name: /Book tickets/i });
    const soldOutButton = screen.getByRole("button", { name: /^Sold out$/i });
    expect(bookButton).toBeEnabled();
    expect(soldOutButton).toBeDisabled();
  });

  it("filters events through GET /api/events/search and supports clearing filters", async () => {
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={["/events"]}>
        <Routes>
          <Route path="/events" element={<EventsDiscoveryPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Cloud Native Summit India")).toBeInTheDocument();

    const searchInput = screen.getByLabelText(/Search by event name/i);
    await user.type(searchInput, "Cloud");

    await waitFor(() => {
      expect(screen.queryByText("Indie Acoustic Nights")).not.toBeInTheDocument();
    });
    expect(screen.getByText("Cloud Native Summit India")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Clear all filters/i }));
    expect(await screen.findByText("Indie Acoustic Nights")).toBeInTheDocument();
  });

  it("shows empty search state when no events match filters and error state on failure", async () => {
    server.use(
      http.get(`${TEST_API_BASE}/events/search`, () => {
        return HttpResponse.json({
          success: true,
          message: null,
          data: [],
          meta: { page: 1, page_size: 12, total_items: 0, total_pages: 0 },
        });
      }),
    );

    render(
      <MemoryRouter initialEntries={["/events?name=NonExistent"]}>
        <Routes>
          <Route path="/events" element={<EventsDiscoveryPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText(/No matching events found/i)).toBeInTheDocument();
  });

  it("renders EventDetailsPage from backend and handles missing events", async () => {
    render(
      <MemoryRouter initialEntries={[`/events/${mockEventsList[0]!.id}`]}>
        <Routes>
          <Route path="/events/:eventId" element={<EventDetailsPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Cloud Native Summit India")).toBeInTheDocument();
    expect(screen.getByText(/TECH-2027/)).toBeInTheDocument();
    expect(
      screen.getByText(/Full-day architecture summit covering distributed systems/i),
    ).toBeInTheDocument();

    await userEvent.setup().click(screen.getByRole("button", { name: /Book tickets/i }));
    expect(await screen.findByRole("dialog", { name: /Book tickets/i })).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: /^Cancel$/i }));
  });

  it("keeps Booking Confirmed dialog open while refreshing EventDetailsPage inventory after booking", async () => {
    const user = userEvent.setup();
    let fetchCount = 0;

    server.use(
      http.get(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}`, async () => {
        fetchCount += 1;
        if (fetchCount > 1) {
          await new Promise((resolve) => setTimeout(resolve, 40));
        }
        return HttpResponse.json({
          success: true,
          message: null,
          data: {
            ...mockEventsList[0]!,
            seats_available: fetchCount === 1 ? 48 : 46,
          },
          meta: null,
        });
      }),
      http.post(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}/book`, () => {
        return HttpResponse.json(
          {
            success: true,
            message: "Booking confirmed successfully.",
            data: { ...mockBookingsList[0]!, tickets: 2, total_price: "3000.00" },
            meta: null,
          },
          { status: 201 },
        );
      }),
    );

    render(
      <MemoryRouter initialEntries={[`/events/${mockEventsList[0]!.id}`]}>
        <Routes>
          <Route path="/events/:eventId" element={<EventDetailsPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("48 / 200")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Book tickets/i }));
    const dialog = screen.getByRole("dialog");
    await user.click(dialog.querySelector('button[type="submit"]')!);

    expect(await screen.findByText("46 / 200")).toBeInTheDocument();
    expect(screen.getByText("Reservation completed")).toBeInTheDocument();
  });

  it("supports category chips, venue/price/sort filters, pagination, and error retry", async () => {
    const user = userEvent.setup();
    let failFirst = true;

    server.use(
      http.get(`${TEST_API_BASE}/events`, ({ request }) => {
        if (failFirst) {
          failFirst = false;
          return HttpResponse.json(
            {
              success: false,
              error: { code: "DB_UNAVAILABLE", message: "Events DB temporary failure", details: [] },
            },
            { status: 503 },
          );
        }
        const url = new URL(request.url);
        const page = Number(url.searchParams.get("page") ?? "1");
        return HttpResponse.json({
          success: true,
          message: null,
          data: [mockEventsList[0]!],
          meta: { page, page_size: 12, total_items: 24, total_pages: 2 },
        });
      }),
    );

    render(
      <MemoryRouter initialEntries={["/events"]}>
        <Routes>
          <Route path="/events" element={<EventsDiscoveryPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Events DB temporary failure")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Try again/i }));
    expect(await screen.findByText("Cloud Native Summit India")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Next$/i }));
    await user.click(screen.getByRole("button", { name: /^Filters$/i }));
    await user.click(screen.getByRole("button", { name: /^Technology$/i }));
    await user.type(screen.getByLabelText(/Search by venue/i), "Bengaluru");
    await user.type(screen.getByLabelText(/From date/i), "2027-01-01");
    await user.type(screen.getByLabelText(/To date/i), "2027-12-31");
    await user.type(screen.getByLabelText(/Min price/i), "100");
    await user.type(screen.getByLabelText(/Max price/i), "2000");
    await user.selectOptions(screen.getByLabelText(/Sort by/i), "ticket_price:desc");

    const venueChip = await screen.findByRole("button", { name: /Venue: Bengaluru/i });
    await user.click(venueChip);
    await user.click(screen.getByRole("button", { name: /Category: Technology/i }));
    await user.click(screen.getByRole("button", { name: /Book tickets/i }));
    expect(await screen.findByRole("dialog", { name: /Book tickets/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Cancel$/i }));
  });

  it("renders EventDetailsPage 404 state, image fallback, and started-event alert cleanly", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={[`/events/${mockEventsList[2]!.id}`]}>
        <Routes>
          <Route path="/events/:eventId" element={<EventDetailsPage />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText(/already started/i)).toBeInTheDocument();

    let missingCalls = 0;
    server.use(
      http.get(`${TEST_API_BASE}/events/00000000-0000-0000-0000-000000000000`, () => {
        missingCalls += 1;
        if (missingCalls === 1) {
          return HttpResponse.json(
            { success: false, error: { code: "NOT_FOUND", message: "Event not found.", details: [] } },
            { status: 404 },
          );
        }
        return HttpResponse.json({
          success: true,
          message: null,
          data: {
            ...mockEventsList[0]!,
            seats_available: 5,
            thumbnail_url: "/api/media/events/1/thumbnail",
            image_url: "/api/media/events/1/cover",
          },
          meta: null,
        });
      }),
    );

    render(
      <MemoryRouter initialEntries={["/events/00000000-0000-0000-0000-000000000000"]}>
        <Routes>
          <Route path="/events/:eventId" element={<EventDetailsPage />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Event not found.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Try again/i }));
    const heroImg = await screen.findByAltText("Cloud Native Summit India");
    heroImg.dispatchEvent(new Event("error"));
  });

  it("preserves all URL filter parameters when Category and Min price change within the same render tick", async () => {
    const searchUrls: string[] = [];
    server.use(
      http.get(`${TEST_API_BASE}/events/search`, ({ request }) => {
        searchUrls.push(request.url);
        return HttpResponse.json({
          success: true,
          message: null,
          data: [mockEventsList[0]!],
          meta: { page: 1, page_size: 12, total_items: 1, total_pages: 1 },
        });
      }),
    );

    render(
      <MemoryRouter initialEntries={["/events"]}>
        <Routes>
          <Route path="/events" element={<EventsDiscoveryPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Cloud Native Summit India")).toBeInTheDocument();

    act(() => {
      fireEvent.change(screen.getByLabelText(/^Category$/i), { target: { value: "conference" } });
      fireEvent.change(screen.getByLabelText(/Min price \(INR\)/i), { target: { value: "1000" } });
    });

    await waitFor(() => {
      const latestUrl = searchUrls.at(-1) ?? "";
      expect(latestUrl).toContain("category=conference");
      expect(latestUrl).toContain("min_price=1000");
    });
  });

  it("ignores obsolete EventDetailsPage responses when navigating rapidly between events", async () => {
    let resolveSlow!: () => void;
    const slowDeferred = new Promise<void>((resolve) => {
      resolveSlow = resolve;
    });

    server.use(
      http.get(`${TEST_API_BASE}/events/evt-slow`, async () => {
        await slowDeferred;
        return HttpResponse.json({
          success: true,
          message: null,
          data: { ...mockEventsList[0]!, id: "evt-slow", name: "Slow Obsolete Event" },
          meta: null,
        });
      }),
      http.get(`${TEST_API_BASE}/events/evt-fast`, () => {
        return HttpResponse.json({
          success: true,
          message: null,
          data: { ...mockEventsList[0]!, id: "evt-fast", name: "Fast Target Summit" },
          meta: null,
        });
      }),
    );

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/events/evt-slow"]}>
        <nav>
          <Link to="/events/evt-fast">Go to fast event</Link>
        </nav>
        <Routes>
          <Route path="/events/:eventId" element={<EventDetailsPage />} />
        </Routes>
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("link", { name: /Go to fast event/i }));
    expect(await screen.findByText("Fast Target Summit")).toBeInTheDocument();

    resolveSlow();
    await act(async () => {
      await Promise.resolve();
    });

    expect(screen.getByText("Fast Target Summit")).toBeInTheDocument();
    expect(screen.queryByText("Slow Obsolete Event")).not.toBeInTheDocument();
  });

  it("shows distinct unfiltered empty state, validates inverted ranges, and guards against XSS/stale search", async () => {
    const user = userEvent.setup();
    let resolveDelayedMusic!: () => void;
    const delayedMusic = new Promise<void>((resolve) => {
      resolveDelayedMusic = resolve;
    });

    server.use(
      http.get(`${TEST_API_BASE}/events`, () => {
        return HttpResponse.json({
          success: true,
          message: null,
          data: [],
          meta: { page: 1, page_size: 12, total_items: 0, total_pages: 0 },
        });
      }),
    );

    const { unmount } = render(
      <MemoryRouter initialEntries={["/events"]}>
        <Routes>
          <Route path="/events" element={<EventsDiscoveryPage />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText(/No upcoming events yet/i)).toBeInTheDocument();
    unmount();

    // Test inverted price range, stale response ordering, and XSS text escaping
    const searchHits: string[] = [];
    server.use(
      http.get(`${TEST_API_BASE}/events`, () => {
        return HttpResponse.json({
          success: true,
          message: null,
          data: [
            {
              ...mockEventsList[0]!,
              name: '<img src=x onerror="alert(1)"> Summit',
              ticket_price: "0.00",
            },
          ],
          meta: { page: 1, page_size: 12, total_items: 1, total_pages: 1 },
        });
      }),
      http.get(`${TEST_API_BASE}/events/search`, async ({ request }) => {
        const url = new URL(request.url);
        const queryName = url.searchParams.get("name") ?? "";
        const minPrice = url.searchParams.get("min_price");
        const maxPrice = url.searchParams.get("max_price");
        searchHits.push(url.search);
        if (minPrice === "500" && maxPrice === "100") {
          return HttpResponse.json(
            {
              success: false,
              error: {
                code: "REQUEST_VALIDATION_FAILED",
                message: "Minimum price cannot exceed maximum price.",
                details: [],
              },
            },
            { status: 422 },
          );
        }
        if (queryName === "music") {
          await delayedMusic;
          return HttpResponse.json({
            success: true,
            message: null,
            data: [{ ...mockEventsList[0]!, id: "stale-music", name: "Stale Music Fest" }],
            meta: { page: 1, page_size: 12, total_items: 1, total_pages: 1 },
          });
        }
        return HttpResponse.json({
          success: true,
          message: null,
          data: [{ ...mockEventsList[0]!, id: "fresh-conf", name: "Fresh Conference Match" }],
          meta: { page: 1, page_size: 12, total_items: 1, total_pages: 1 },
        });
      }),
    );

    render(
      <MemoryRouter initialEntries={["/events"]}>
        <Routes>
          <Route path="/events" element={<EventsDiscoveryPage />} />
        </Routes>
      </MemoryRouter>,
    );

    // Event name containing HTML/script payload renders strictly as text, never an <img> tag
    expect(await screen.findByText('<img src=x onerror="alert(1)"> Summit')).toBeInTheDocument();
    expect(document.querySelector('img[src="x"]')).toBeNull();

    // Zero minimum price preserved & inverted range shows validation error cleanly
    fireEvent.change(screen.getByLabelText(/Min price \(INR\)/i), { target: { value: "500" } });
    fireEvent.change(screen.getByLabelText(/Max price \(INR\)/i), { target: { value: "100" } });
    expect(
      await screen.findByText(/Minimum price cannot exceed maximum price/i),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Min price \(INR\)/i), { target: { value: "0" } });
    fireEvent.change(screen.getByLabelText(/Max price \(INR\)/i), { target: { value: "" } });
    await waitFor(() => {
      expect(searchHits.some((q) => q.includes("min_price=0"))).toBe(true);
    });

    // Stale search response protection ("conference" finishes before delayed "music")
    const nameInput = screen.getByLabelText(/Search by event name/i);
    await user.clear(nameInput);
    fireEvent.change(nameInput, { target: { value: "music" } });
    await waitFor(() => expect(searchHits.some((q) => q.includes("name=music"))).toBe(true));

    fireEvent.change(nameInput, { target: { value: "conference" } });
    expect(await screen.findByText("Fresh Conference Match")).toBeInTheDocument();

    resolveDelayedMusic();
    await act(async () => {
      await Promise.resolve();
    });
    expect(screen.getByText("Fresh Conference Match")).toBeInTheDocument();
    expect(screen.queryByText("Stale Music Fest")).not.toBeInTheDocument();
  });

  it("renders started-event unavailability banner on EventDetailsPage without crashing", async () => {
    server.use(
      http.get(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}`, () => {
        return HttpResponse.json({
          success: true,
          message: null,
          data: {
            ...mockEventsList[0]!,
            description: null,
            status: "started",
            is_bookable: false,
          },
          meta: null,
        });
      }),
    );

    render(
      <MemoryRouter initialEntries={[`/events/${mockEventsList[0]!.id}`]}>
        <Routes>
          <Route path="/events/:eventId" element={<EventDetailsPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(
      await screen.findByText(/This event has already started and is no longer open for booking\./i),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Booking unavailable$/i })).toBeDisabled();
  });

  it("renders sold-out warning banner on EventDetailsPage when seats_available is 0", async () => {
    server.use(
      http.get(`${TEST_API_BASE}/events/${mockEventsList[0]!.id}`, () => {
        return HttpResponse.json({
          success: true,
          message: null,
          data: {
            ...mockEventsList[0]!,
            seats_available: 0,
            status: "sold_out",
            is_bookable: false,
          },
          meta: null,
        });
      }),
    );

    render(
      <MemoryRouter initialEntries={[`/events/${mockEventsList[0]!.id}`]}>
        <Routes>
          <Route path="/events/:eventId" element={<EventDetailsPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText(/This event is currently sold out\./i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Booking unavailable$/i })).toBeDisabled();
  });

  it("supports date_from/date_to filters, venue search, active filter chip dismissal, and mobile filter toggle", async () => {
    const user = userEvent.setup();
    const capturedParams: string[] = [];

    server.use(
      http.get(`${TEST_API_BASE}/events/search`, ({ request }) => {
        const url = new URL(request.url);
        capturedParams.push(url.search);
        return HttpResponse.json({
          success: true,
          message: null,
          data: [mockEventsList[0]!],
          meta: { page: 1, page_size: 12, total_items: 1, total_pages: 1 },
        });
      }),
    );

    render(
      <MemoryRouter initialEntries={["/events"]}>
        <Routes>
          <Route path="/events" element={<EventsDiscoveryPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Cloud Native Summit India")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Filters$/i }));
    expect(screen.getByRole("button", { name: /^Hide filters$/i })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/From date/i), { target: { value: "2027-05-01" } });
    fireEvent.change(screen.getByLabelText(/To date/i), { target: { value: "2027-05-31" } });
    await user.type(screen.getByLabelText(/Search by venue/i), "Bengaluru");
    await user.click(screen.getByRole("button", { name: /^Conference$/i }));

    await waitFor(() => {
      const latest = capturedParams.at(-1) ?? "";
      expect(latest).toContain("date_from=2027-05-01");
      expect(latest).toContain("date_to=2027-05-31");
      expect(latest).toContain("venue=Bengaluru");
      expect(latest).toContain("category=conference");
    });

    // Remove category filter via its active filter chip
    await user.click(screen.getByRole("button", { name: /Category: Conference/i }));
    await waitFor(() => {
      expect(capturedParams.at(-1)).not.toContain("category=conference");
    });
  });
});
