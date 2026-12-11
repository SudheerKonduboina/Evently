export const EVENT_CATEGORIES = [
  "concert",
  "conference",
  "sports",
  "theatre",
  "workshop",
  "technology",
  "education",
  "business",
  "festival",
  "entertainment",
  "other",
] as const;

export type EventCategory = (typeof EVENT_CATEGORIES)[number];

export type EventLifecycleStatus = "upcoming" | "sold_out" | "started" | "deleted";

export type EventSortField =
  | "event_datetime"
  | "ticket_price"
  | "name"
  | "created_at"
  | "seats_available";

export type SortDirection = "asc" | "desc";

export interface EventItem {
  id: string;
  event_code: string;
  name: string;
  description: string | null;
  venue: string;
  category: EventCategory;
  event_datetime: string;
  ticket_price: string;
  total_capacity: number;
  seats_available: number;
  status: EventLifecycleStatus;
  is_bookable: boolean;
  media_id: string | null;
  image_url: string | null;
  thumbnail_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface EventSearchParams {
  name?: string;
  venue?: string;
  category?: EventCategory | "";
  date_from?: string;
  date_to?: string;
  min_price?: string;
  max_price?: string;
  sort_by?: EventSortField;
  sort_order?: SortDirection;
  page?: number;
  page_size?: number;
}

export interface EventCreatePayload {
  event_code: string;
  name: string;
  description: string | null;
  venue: string;
  category: EventCategory;
  event_datetime: string;
  ticket_price: string;
  seats_available: number;
  media_id: string | null;
}

export interface EventUpdatePayload {
  event_code: string;
  name: string;
  description: string | null;
  venue: string;
  category: EventCategory;
  event_datetime: string;
  ticket_price: string;
  media_id: string | null;
}

export interface AddSeatsPayload {
  seats: number;
}

export interface AddSeatsResult {
  event_id: string;
  seats_added: number;
  total_capacity: number;
  seats_available: number;
}

export interface MediaUploadResult {
  media_id: string;
  image_url: string;
  thumbnail_url: string;
  width: number;
  height: number;
  content_type: string;
  size_bytes: number;
}
