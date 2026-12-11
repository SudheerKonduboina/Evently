import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import { apiClient } from "../apiClient";
import { useAuthStore } from "../../stores/auth.store";
import { mockUserCustomer, TEST_API_BASE } from "../../test/mocks/handlers";
import { server } from "../../test/mocks/server";
import { AppApiError } from "../../utils/errors";

describe("apiClient", () => {
  beforeEach(() => {
    useAuthStore.getState().resetAuth();
  });

  it("attaches Bearer authorization header when authenticated", async () => {
    useAuthStore.getState().setSession({
      access_token: "active-jwt-token",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserCustomer,
    });

    let capturedAuthHeader: string | null = null;
    server.use(
      http.get(`${TEST_API_BASE}/events`, ({ request }) => {
        capturedAuthHeader = request.headers.get("authorization");
        return HttpResponse.json({
          success: true,
          message: null,
          data: [],
          meta: { page: 1, page_size: 12, total_items: 0, total_pages: 0 },
        });
      }),
    );

    await apiClient.get("/events");
    expect(capturedAuthHeader).toBe("Bearer active-jwt-token");
  });

  it("refreshes access token once on 401 and retries original request", async () => {
    useAuthStore.getState().setSession({
      access_token: "expired-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserCustomer,
    });

    let eventAttempts = 0;
    server.use(
      http.post(`${TEST_API_BASE}/auth/refresh`, () => {
        return HttpResponse.json({
          success: true,
          message: null,
          data: {
            access_token: "fresh-jwt",
            token_type: "bearer",
            expires_in: 900,
            user: mockUserCustomer,
          },
          meta: null,
        });
      }),
      http.get(`${TEST_API_BASE}/events`, ({ request }) => {
        eventAttempts += 1;
        if (request.headers.get("authorization") === "Bearer expired-jwt") {
          return HttpResponse.json(
            {
              success: false,
              error: { code: "TOKEN_EXPIRED", message: "Expired token", details: [] },
            },
            { status: 401 },
          );
        }
        return HttpResponse.json({
          success: true,
          message: null,
          data: [],
          meta: null,
        });
      }),
    );

    const response = await apiClient.get("/events");
    expect(response.status).toBe(200);
    expect(eventAttempts).toBe(2);
    expect(useAuthStore.getState().accessToken).toBe("fresh-jwt");
  });

  it("normalizes backend validation errors into AppApiError", async () => {
    server.use(
      http.post(`${TEST_API_BASE}/events/not-valid/book`, () => {
        return HttpResponse.json(
          {
            success: false,
            error: {
              code: "VALIDATION_ERROR",
              message: "Invalid booking quantity.",
              details: [{ field: "tickets", message: "Must be >= 1" }],
            },
          },
          { status: 422 },
        );
      }),
    );

    await expect(apiClient.post("/events/not-valid/book", { tickets: 0 })).rejects.toBeInstanceOf(
      AppApiError,
    );
  });

  it("never sends Bearer token to unapproved external origins and coordinates single-flight refresh", async () => {
    useAuthStore.getState().setSession({
      access_token: "secret-user-jwt",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserCustomer,
    });

    let externalAuthHeader: string | null = null;
    let refreshCount = 0;

    server.use(
      http.get("https://untrusted.example/leak", ({ request }) => {
        externalAuthHeader = request.headers.get("authorization");
        return HttpResponse.json({ ok: true });
      }),
      http.post(`${TEST_API_BASE}/auth/refresh`, () => {
        refreshCount += 1;
        return HttpResponse.json({
          success: true,
          message: null,
          data: {
            access_token: "single-flight-jwt",
            token_type: "bearer",
            expires_in: 900,
            user: mockUserCustomer,
          },
          meta: null,
        });
      }),
      http.get(`${TEST_API_BASE}/bookings/me`, ({ request }) => {
        if (request.headers.get("authorization") === "Bearer secret-user-jwt") {
          return HttpResponse.json(
            {
              success: false,
              error: { code: "TOKEN_EXPIRED", message: "Expired", details: [] },
            },
            { status: 401 },
          );
        }
        return HttpResponse.json({ success: true, message: null, data: [], meta: null });
      }),
    );

    await apiClient.get("https://untrusted.example/leak");
    expect(externalAuthHeader).toBeNull();

    const [resA, resB] = await Promise.all([
      apiClient.get("/bookings/me"),
      apiClient.get("/bookings/me"),
    ]);
    expect(resA.status).toBe(200);
    expect(resB.status).toBe(200);
    expect(refreshCount).toBe(1);
  });
});
