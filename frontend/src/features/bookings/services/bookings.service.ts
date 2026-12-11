import { apiClient } from "../../../services/apiClient";
import { useAuthStore } from "../../../stores/auth.store";
import type { ApiSuccessResponse, PaginationMeta } from "../../../types/api";
import type {
  BookingItem,
  BookingStatus,
  CancelBookingResult,
  TicketVerificationResult,
} from "../../../types/booking";
import { AppApiError } from "../../../utils/errors";

export interface PaginatedBookings {
  items: BookingItem[];
  meta: PaginationMeta;
}

const DEFAULT_META: PaginationMeta = {
  page: 1,
  page_size: 12,
  total_items: 0,
  total_pages: 0,
};

export async function createBooking(
  eventId: string,
  tickets: number,
  idempotencyKey?: string,
): Promise<BookingItem> {
  const response = await apiClient.post<ApiSuccessResponse<BookingItem>>(
    `/events/${encodeURIComponent(eventId)}/book`,
    { tickets },
    {
      timeout: 15_000,
      ...(idempotencyKey ? { headers: { "Idempotency-Key": idempotencyKey } } : {}),
    },
  );
  return response.data.data;
}

export async function getMyBookings(
  params?: {
    status?: BookingStatus | "";
    sort_order?: "asc" | "desc";
    page?: number;
    page_size?: number;
  },
  signal?: AbortSignal,
): Promise<PaginatedBookings> {
  const query: Record<string, string | number> = {
    sort_order: params?.sort_order ?? "desc",
    page: params?.page ?? 1,
    page_size: params?.page_size ?? 12,
  };
  if (params?.status) {
    query.status = params.status;
  }

  const response = await apiClient.get<ApiSuccessResponse<BookingItem[]>>(
    "/bookings/me",
    { params: query, signal },
  );
  return {
    items: response.data.data,
    meta: response.data.meta ?? DEFAULT_META,
  };
}

export async function getBookingById(
  bookingId: string,
  signal?: AbortSignal,
): Promise<BookingItem> {
  const response = await apiClient.get<ApiSuccessResponse<BookingItem>>(
    `/bookings/${encodeURIComponent(bookingId)}`,
    { signal },
  );
  return response.data.data;
}

export async function cancelBooking(
  bookingId: string,
): Promise<CancelBookingResult> {
  const response = await apiClient.post<ApiSuccessResponse<CancelBookingResult>>(
    `/bookings/${encodeURIComponent(bookingId)}/cancel`,
  );
  return response.data.data;
}

export async function downloadBookingTicketPdf(
  bookingId: string,
  bookingReference: string,
): Promise<void> {
  const epochAtStart = useAuthStore.getState().sessionEpoch;
  const controller = new AbortController();

  const unsubscribe = useAuthStore.subscribe((state) => {
    if (state.sessionEpoch !== epochAtStart) {
      controller.abort();
    }
  });

  try {
    const response = await apiClient.get<Blob>(
      `/bookings/${encodeURIComponent(bookingId)}/ticket`,
      {
        responseType: "blob",
        timeout: 30_000,
        signal: controller.signal,
        headers: { Accept: "application/pdf" },
      },
    );

    // Discard late binary downloads if the user logged out or switched accounts mid-flight.
    if (useAuthStore.getState().sessionEpoch !== epochAtStart) {
      return;
    }

    const contentType = String(response.headers["content-type"] ?? "");
    if (contentType && !contentType.includes("application/pdf")) {
      throw new AppApiError({
        code: "INVALID_TICKET_RESPONSE",
        message: "Received an unexpected ticket response format.",
      });
    }

    const blob =
      response.data instanceof Blob
        ? response.data
        : new Blob([response.data], { type: "application/pdf" });

    const objectUrl = URL.createObjectURL(blob);
    try {
      const safeRef = bookingReference.replace(/[^A-Za-z0-9_-]/g, "_");
      const link = document.createElement("a");
      link.href = objectUrl;
      link.download = `evently-ticket-${safeRef}.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
    } finally {
      URL.revokeObjectURL(objectUrl);
    }
  } finally {
    unsubscribe();
  }
}

export async function verifyTicketToken(
  token: string,
): Promise<TicketVerificationResult> {
  const response = await apiClient.post<ApiSuccessResponse<TicketVerificationResult>>(
    "/tickets/verify",
    { token },
  );
  return response.data.data;
}
