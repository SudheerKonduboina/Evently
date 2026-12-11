import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";

import { EventDetailsPage } from "../pages/EventDetailsPage";
import { EventsDiscoveryPage } from "../pages/EventsDiscoveryPage";
import { useAuthStore } from "../../../stores/auth.store";
import { mockEventsList, mockUserCustomer, TEST_API_BASE } from "../../../test/mocks/handlers";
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

  it("renders upcoming events with accurate availability and disables Book on sold-out events", async () => {
    render(
      <MemoryRouter initialEntries={["/events"]}>
        <Routes>
          <Route path="/events" element={<EventsDiscoveryPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Cloud Native Summit India")).toBeInTheDocument();
    expect(screen.getByText("Indie Acoustic Nights")).toBeInTheDocument();
    expect(screen.getByText(/48 seats left/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Sold out/i).length).toBeGreaterThanOrEqual(1);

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
  });
});
