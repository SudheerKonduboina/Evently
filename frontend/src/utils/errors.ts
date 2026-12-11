import axios from "axios";

import type { ApiErrorResponse, ErrorDetailItem } from "../types/api";

export class AppApiError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly details: ErrorDetailItem[];
  public readonly requestId: string | null;
  public readonly isNetworkError: boolean;
  public readonly isTimeout: boolean;

  constructor(params: {
    message: string;
    status?: number;
    code?: string;
    details?: ErrorDetailItem[];
    requestId?: string | null;
    isNetworkError?: boolean;
    isTimeout?: boolean;
  }) {
    super(params.message);
    this.name = "AppApiError";
    this.status = params.status ?? 0;
    this.code = params.code ?? "UNKNOWN_ERROR";
    this.details = params.details ?? [];
    this.requestId = params.requestId ?? null;
    this.isNetworkError = params.isNetworkError ?? false;
    this.isTimeout = params.isTimeout ?? false;
  }
}

function isApiErrorEnvelope(data: unknown): data is ApiErrorResponse {
  if (typeof data !== "object" || data === null) {
    return false;
  }
  const candidate = data as Record<string, unknown>;
  return (
    candidate.success === false &&
    typeof candidate.error === "object" &&
    candidate.error !== null
  );
}

export function normalizeApiError(error: unknown): AppApiError {
  if (error instanceof AppApiError) {
    return error;
  }

  if (axios.isAxiosError(error)) {
    const status = error.response?.status ?? 0;
    const responseData = error.response?.data;

    if (isApiErrorEnvelope(responseData)) {
      return new AppApiError({
        status,
        code: responseData.error.code || "API_ERROR",
        message: responseData.error.message || "Request could not be completed.",
        details: Array.isArray(responseData.error.details)
          ? responseData.error.details
          : [],
        requestId: responseData.error.request_id ?? null,
      });
    }

    if (error.code === "ECONNABORTED") {
      return new AppApiError({
        status: 0,
        code: "REQUEST_TIMEOUT",
        message: "The request timed out. Please check your connection and try again.",
        isNetworkError: true,
        isTimeout: true,
      });
    }

    if (!error.response) {
      return new AppApiError({
        status: 0,
        code: "NETWORK_UNAVAILABLE",
        message: "Unable to reach the server. Please check that the backend is running.",
        isNetworkError: true,
      });
    }

    return new AppApiError({
      status,
      code: `HTTP_${status}`,
      message: "An unexpected server response was received.",
    });
  }

  if (error instanceof Error) {
    return new AppApiError({
      code: "UNEXPECTED_ERROR",
      message: error.message || "An unexpected error occurred.",
    });
  }

  return new AppApiError({
    code: "UNEXPECTED_ERROR",
    message: "An unexpected error occurred.",
  });
}

export function sanitizeReturnPath(rawPath: string | null | undefined, fallback = "/events"): string {
  if (!rawPath) {
    return fallback;
  }
  const trimmed = rawPath.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//") || trimmed.includes("://")) {
    return fallback;
  }
  return trimmed;
}
