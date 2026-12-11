import { AxiosError, AxiosHeaders } from "axios";
import { describe, expect, it } from "vitest";

import {
  AppApiError,
  normalizeApiError,
  normalizeApiErrorAsync,
  sanitizeReturnPath,
} from "../../utils/errors";

describe("normalizeApiError", () => {
  it("extracts standardized FastAPI error envelopes", () => {
    const axiosErr = new AxiosError(
      "Conflict",
      "ERR_BAD_REQUEST",
      undefined,
      undefined,
      {
        status: 409,
        statusText: "Conflict",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: {
          success: false,
          error: {
            code: "DUPLICATE_EVENT_CODE",
            message: "Event code EVT-101 already exists.",
            details: [{ field: "event_code", message: "Must be unique", code: "unique" }],
            request_id: "req-123",
          },
        },
      },
    );

    const normalized = normalizeApiError(axiosErr);
    expect(normalized).toBeInstanceOf(AppApiError);
    expect(normalized.status).toBe(409);
    expect(normalized.code).toBe("DUPLICATE_EVENT_CODE");
    expect(normalized.message).toBe("Event code EVT-101 already exists.");
    expect(normalized.details).toHaveLength(1);
    expect(normalized.requestId).toBe("req-123");
  });

  it("handles timeouts and offline network failures safely", () => {
    const timeoutErr = new AxiosError("timeout", "ECONNABORTED");
    const networkErr = new AxiosError("Network Error", "ERR_NETWORK");

    expect(normalizeApiError(timeoutErr).isTimeout).toBe(true);
    expect(normalizeApiError(timeoutErr).code).toBe("REQUEST_TIMEOUT");
    expect(normalizeApiError(networkErr).isNetworkError).toBe(true);
    expect(normalizeApiError(networkErr).code).toBe("NETWORK_UNAVAILABLE");
  });

  it("returns existing AppApiError untouched and wraps unknown values", () => {
    const existing = new AppApiError({ status: 403, code: "FORBIDDEN", message: "Denied" });
    expect(normalizeApiError(existing)).toBe(existing);
    expect(normalizeApiError(new Error("Boom")).message).toBe("Boom");
    expect(normalizeApiError("unknown").code).toBe("UNEXPECTED_ERROR");
  });
});

describe("sanitizeReturnPath", () => {
  it("allows safe relative internal routes and blocks open redirects", () => {
    expect(sanitizeReturnPath("/events/123")).toBe("/events/123");
    expect(sanitizeReturnPath("/bookings?status=confirmed")).toBe("/bookings?status=confirmed");
    expect(sanitizeReturnPath("https://evil.com")).toBe("/events");
    expect(sanitizeReturnPath("//evil.com/phish")).toBe("/events");
    expect(sanitizeReturnPath(null)).toBe("/events");
  });
});

describe("normalizeApiErrorAsync", () => {
  it("decodes JSON envelopes from string, ArrayBuffer, and fallback payloads", async () => {
    const jsonText = JSON.stringify({
      success: false,
      error: {
        code: "TICKET_NOT_AVAILABLE",
        message: "Cancelled bookings cannot be downloaded.",
        details: [],
      },
    });
    const encodedBuffer = new TextEncoder().encode(jsonText).buffer;

    const strError = new AxiosError("Conflict", "ERR_BAD_REQUEST", undefined, undefined, {
      status: 409,
      statusText: "Conflict",
      headers: {},
      config: { headers: new AxiosHeaders() },
      data: jsonText,
    });
    const bufError = new AxiosError("Conflict", "ERR_BAD_REQUEST", undefined, undefined, {
      status: 409,
      statusText: "Conflict",
      headers: {},
      config: { headers: new AxiosHeaders() },
      data: encodedBuffer,
    });
    const invalidJsonError = new AxiosError("Bad Gateway", "ERR_BAD_RESPONSE", undefined, undefined, {
      status: 502,
      statusText: "Bad Gateway",
      headers: {},
      config: { headers: new AxiosHeaders() },
      data: "not-json",
    });

    const decodedStr = await normalizeApiErrorAsync(strError);
    const decodedBuf = await normalizeApiErrorAsync(bufError);
    const decodedFallback = await normalizeApiErrorAsync(invalidJsonError);

    expect(decodedStr.message).toBe("Cancelled bookings cannot be downloaded.");
    expect(decodedBuf.code).toBe("TICKET_NOT_AVAILABLE");
    expect(decodedFallback.code).toBe("HTTP_502");
  });

  it("rejects backslash/javascript redirects and normalizes non-Axios rejections", async () => {
    expect(sanitizeReturnPath("\\\\evil.example")).toBe("/events");
    expect(sanitizeReturnPath("javascript:alert(1)")).toBe("/events");
    expect(sanitizeReturnPath("")).toBe("/events");

    const canceledErr = new AxiosError("canceled", "ERR_CANCELED");
    expect(normalizeApiError(canceledErr).isNetworkError).toBe(true);

    const asyncWrapped = await normalizeApiErrorAsync(new Error("Offline failure"));
    expect(asyncWrapped.message).toBe("Offline failure");
  });
});
