import { http, HttpResponse } from "msw";

import type { BookingItem } from "../../types/booking";
import type { EventItem } from "../../types/event";
import type { UserPublic } from "../../types/auth";

export const TEST_API_BASE = "http://localhost:8000/api";

export const mockUserCustomer: UserPublic = {
  id: "11111111-1111-4111-8111-111111111111",
  name: "Aarav Sharma",
  email: "aarav@example.com",
  role: "user",
};

export const mockUserAdmin: UserPublic = {
  id: "22222222-2222-4222-8222-222222222222",
  name: "Priya Nair",
  email: "admin@evently.local",
  role: "admin",
};

export const mockEventsList: EventItem[] = [
  {
    id: "33333333-3333-4333-8333-333333333331",
    event_code: "TECH-2027",
    name: "Cloud Native Summit India",
    description: "Full-day architecture summit covering distributed systems and Postgres.",
    venue: "Bengaluru International Exhibition Centre",
    category: "technology",
    event_datetime: "2027-05-20T04:30:00Z",
    ticket_price: "1500.00",
    total_capacity: 200,
    seats_available: 48,
    status: "upcoming",
    is_bookable: true,
    media_id: null,
    image_url: null,
    thumbnail_url: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
  },
  {
    id: "33333333-3333-4333-8333-333333333332",
    event_code: "MUSIC-909",
    name: "Indie Acoustic Nights",
    description: "An intimate evening of acoustic performances.",
    venue: "Shanmukhananda Hall, Mumbai",
    category: "concert",
    event_datetime: "2027-06-12T13:30:00Z",
    ticket_price: "999.00",
    total_capacity: 100,
    seats_available: 0,
    status: "sold_out",
    is_bookable: false,
    media_id: null,
    image_url: null,
    thumbnail_url: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
  },
  {
    id: "33333333-3333-4333-8333-333333333333",
    event_code: "PAST-001",
    name: "Winter Craftsmanship Forum",
    description: "Past workshop session.",
    venue: "Hyderabad Tech Park",
    category: "workshop",
    event_datetime: "2025-01-10T05:00:00Z",
    ticket_price: "500.00",
    total_capacity: 50,
    seats_available: 12,
    status: "started",
    is_bookable: false,
    media_id: null,
    image_url: null,
    thumbnail_url: null,
    created_at: "2024-12-01T10:00:00Z",
    updated_at: "2024-12-01T10:00:00Z",
  },
];

export const mockBookingsList: BookingItem[] = [
  {
    id: "44444444-4444-4444-8444-444444444441",
    booking_reference: "BK-20270520-ABCD",
    event_id: mockEventsList[0]!.id,
    event_code: mockEventsList[0]!.event_code,
    event_name: mockEventsList[0]!.name,
    event_venue: mockEventsList[0]!.venue,
    event_datetime: mockEventsList[0]!.event_datetime,
    event_thumbnail_url: null,
    tickets: 2,
    unit_price: "1500.00",
    total_price: "3000.00",
    currency: "INR",
    status: "confirmed",
    booked_at: "2026-12-10T09:00:00Z",
    cancelled_at: null,
    can_cancel: true,
    can_download_ticket: true,
    event_has_started: false,
    ticket_download_url: "/api/bookings/44444444-4444-4444-8444-444444444441/ticket",
  },
  {
    id: "44444444-4444-4444-8444-444444444442",
    booking_reference: "BK-20250110-EFGH",
    event_id: mockEventsList[2]!.id,
    event_code: mockEventsList[2]!.event_code,
    event_name: mockEventsList[2]!.name,
    event_venue: mockEventsList[2]!.venue,
    event_datetime: mockEventsList[2]!.event_datetime,
    event_thumbnail_url: null,
    tickets: 1,
    unit_price: "500.00",
    total_price: "500.00",
    currency: "INR",
    status: "cancelled",
    booked_at: "2024-12-20T09:00:00Z",
    cancelled_at: "2024-12-22T11:00:00Z",
    can_cancel: false,
    can_download_ticket: false,
    event_has_started: true,
    ticket_download_url: null,
  },
];

export const handlers = [
  http.post(`${TEST_API_BASE}/auth/refresh`, () => {
    return HttpResponse.json(
      {
        success: false,
        error: {
          code: "INVALID_REFRESH_TOKEN",
          message: "No active session found.",
          details: [],
        },
      },
      { status: 401 },
    );
  }),

  http.post(`${TEST_API_BASE}/auth/login`, async ({ request }) => {
    const body = (await request.json()) as { email: string; password: string };
    const isAdmin = body.email.includes("admin");
    return HttpResponse.json({
      success: true,
      message: "Login successful.",
      data: {
        access_token: "test-jwt-token",
        token_type: "bearer",
        expires_in: 900,
        user: isAdmin ? mockUserAdmin : mockUserCustomer,
      },
      meta: null,
    });
  }),

  http.post(`${TEST_API_BASE}/auth/register`, async ({ request }) => {
    const body = (await request.json()) as { name: string; email: string };
    return HttpResponse.json(
      {
        success: true,
        message: "Account created successfully.",
        data: {
          id: "55555555-5555-4555-8555-555555555555",
          name: body.name,
          email: body.email,
          role: "user",
        },
        meta: null,
      },
      { status: 201 },
    );
  }),

  http.post(`${TEST_API_BASE}/auth/logout`, () => {
    return HttpResponse.json({
      success: true,
      message: "Logged out successfully.",
      data: { logged_out: true },
      meta: null,
    });
  }),

  http.get(`${TEST_API_BASE}/auth/me`, () => {
    return HttpResponse.json({
      success: true,
      message: null,
      data: mockUserCustomer,
      meta: null,
    });
  }),

  http.get(`${TEST_API_BASE}/events`, () => {
    const upcoming = mockEventsList.filter((item) => item.status !== "started");
    return HttpResponse.json({
      success: true,
      message: null,
      data: upcoming,
      meta: { page: 1, page_size: 12, total_items: upcoming.length, total_pages: 1 },
    });
  }),

  http.get(`${TEST_API_BASE}/events/search`, ({ request }) => {
    const url = new URL(request.url);
    const name = (url.searchParams.get("name") ?? "").toLowerCase();
    const venue = (url.searchParams.get("venue") ?? "").toLowerCase();
    const category = url.searchParams.get("category") ?? "";
    const filtered = mockEventsList.filter((item) => {
      if (item.status === "started") return false;
      if (name && !item.name.toLowerCase().includes(name)) return false;
      if (venue && !item.venue.toLowerCase().includes(venue)) return false;
      if (category && item.category !== category) return false;
      return true;
    });
    return HttpResponse.json({
      success: true,
      message: null,
      data: filtered,
      meta: {
        page: 1,
        page_size: 12,
        total_items: filtered.length,
        total_pages: filtered.length > 0 ? 1 : 0,
      },
    });
  }),

  http.get(`${TEST_API_BASE}/events/:eventId`, ({ params }) => {
    const found = mockEventsList.find((item) => item.id === params.eventId);
    if (!found) {
      return HttpResponse.json(
        {
          success: false,
          error: { code: "EVENT_NOT_FOUND", message: "Event not found.", details: [] },
        },
        { status: 404 },
      );
    }
    return HttpResponse.json({ success: true, message: null, data: found, meta: null });
  }),

  http.get(`${TEST_API_BASE}/admin/events`, () => {
    return HttpResponse.json({
      success: true,
      message: null,
      data: mockEventsList,
      meta: { page: 1, page_size: 12, total_items: mockEventsList.length, total_pages: 1 },
    });
  }),

  http.get(`${TEST_API_BASE}/bookings/me`, () => {
    return HttpResponse.json({
      success: true,
      message: null,
      data: mockBookingsList,
      meta: { page: 1, page_size: 12, total_items: mockBookingsList.length, total_pages: 1 },
    });
  }),

  http.get(`${TEST_API_BASE}/bookings/:bookingId`, ({ params }) => {
    const found = mockBookingsList.find((b) => b.id === params.bookingId);
    if (!found) {
      return HttpResponse.json(
        {
          success: false,
          error: { code: "BOOKING_NOT_FOUND", message: "Booking not found.", details: [] },
        },
        { status: 404 },
      );
    }
    return HttpResponse.json({ success: true, message: null, data: found, meta: null });
  }),
];
