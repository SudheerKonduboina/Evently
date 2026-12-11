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

async function readErrorPayloadText(data: unknown): Promise<string | null> {
  if (typeof data === "string") {
    return data;
  }
  const tag = Object.prototype.toString.call(data);
  if (tag === "[object ArrayBuffer]" || data instanceof ArrayBuffer) {
    return new TextDecoder().decode(data as ArrayBuffer);
  }
  if (ArrayBuffer.isView(data)) {
    return new TextDecoder().decode(data);
  }
  if (tag === "[object Blob]" || (typeof Blob !== "undefined" && data instanceof Blob)) {
    const blob = data as Blob;
    if (typeof blob.text === "function") {
      return blob.text();
    }
    if (typeof FileReader !== "undefined") {
      return new Promise<string | null>((resolve) => {
        const reader = new FileReader();
        reader.onload = () => resolve(typeof reader.result === "string" ? reader.result : null);
        reader.onerror = () => resolve(null);
        reader.readAsText(blob);
      });
    }
  }
  return null;
}

export async function normalizeApiErrorAsync(error: unknown): Promise<AppApiError> {
  if (axios.isAxiosError(error) && error.response) {
    const status = error.response.status;
    try {
      const rawText = await readErrorPayloadText(error.response.data);
      if (rawText) {
        const parsed: unknown = JSON.parse(rawText);
        if (isApiErrorEnvelope(parsed)) {
          return new AppApiError({
            status,
            code: parsed.error.code || "API_ERROR",
            message: parsed.error.message || "Request could not be completed.",
            details: Array.isArray(parsed.error.details) ? parsed.error.details : [],
            requestId: parsed.error.request_id ?? null,
          });
        }
      }
    } catch {
      // Fall through to standard error normalization if blob payload is not JSON.
    }
  }
  return normalizeApiError(error);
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
