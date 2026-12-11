export type BookingStatus = "confirmed" | "cancelled";

export interface CreateBookingPayload {
  tickets: number;
}

export interface BookingItem {
  id: string;
  booking_reference: string;
  event_id: string;
  event_code: string;
  event_name: string;
  event_venue: string;
  event_datetime: string;
  event_thumbnail_url: string | null;
  tickets: number;
  unit_price: string;
  total_price: string;
  currency: string;
  status: BookingStatus;
  booked_at: string;
  cancelled_at: string | null;
  can_cancel: boolean;
  can_download_ticket: boolean;
  event_has_started: boolean;
  ticket_download_url: string | null;
}

export interface CancelBookingResult {
  id: string;
  booking_reference: string;
  status: BookingStatus;
  tickets_restored: number;
  cancelled_at: string;
  can_cancel: boolean;
  can_download_ticket: boolean;
}

export interface VerifyTicketPayload {
  token: string;
}

export interface TicketVerificationResult {
  is_valid: boolean;
  verification_status: string;
  booking_reference: string | null;
  event_name: string | null;
  ticket_quantity: number | null;
  event_datetime: string | null;
  verified_at: string | null;
  message: string | null;
}
