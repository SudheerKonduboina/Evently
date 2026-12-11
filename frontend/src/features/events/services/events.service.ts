import { apiClient } from "../../../services/apiClient";
import type { ApiSuccessResponse, PaginationMeta } from "../../../types/api";
import type {
  AddSeatsResult,
  EventCreatePayload,
  EventItem,
  EventSearchParams,
  EventUpdatePayload,
  MediaUploadResult,
} from "../../../types/event";

export interface PaginatedEvents {
  items: EventItem[];
  meta: PaginationMeta;
}

const DEFAULT_META: PaginationMeta = {
  page: 1,
  page_size: 12,
  total_items: 0,
  total_pages: 0,
};

export async function listUpcomingEvents(
  page = 1,
  pageSize = 12,
  signal?: AbortSignal,
): Promise<PaginatedEvents> {
  const response = await apiClient.get<ApiSuccessResponse<EventItem[]>>("/events", {
    params: { page, page_size: pageSize },
    signal,
  });
  return {
    items: response.data.data,
    meta: response.data.meta ?? DEFAULT_META,
  };
}

export async function searchEvents(
  params: EventSearchParams,
  signal?: AbortSignal,
): Promise<PaginatedEvents> {
  const query: Record<string, string | number> = {};
  if (params.name?.trim()) query.name = params.name.trim();
  if (params.venue?.trim()) query.venue = params.venue.trim();
  if (params.category) query.category = params.category;
  if (params.date_from) query.date_from = params.date_from;
  if (params.date_to) query.date_to = params.date_to;
  if (params.min_price) query.min_price = params.min_price;
  if (params.max_price) query.max_price = params.max_price;
  if (params.sort_by) query.sort_by = params.sort_by;
  if (params.sort_order) query.sort_order = params.sort_order;
  query.page = params.page ?? 1;
  query.page_size = params.page_size ?? 12;

  const response = await apiClient.get<ApiSuccessResponse<EventItem[]>>(
    "/events/search",
    {
      params: query,
      signal,
    },
  );
  return {
    items: response.data.data,
    meta: response.data.meta ?? DEFAULT_META,
  };
}

export async function getEventById(
  eventId: string,
  signal?: AbortSignal,
): Promise<EventItem> {
  const response = await apiClient.get<ApiSuccessResponse<EventItem>>(
    `/events/${encodeURIComponent(eventId)}`,
    { signal },
  );
  return response.data.data;
}

export async function listAdminEvents(
  page = 1,
  pageSize = 12,
  signal?: AbortSignal,
): Promise<PaginatedEvents> {
  const response = await apiClient.get<ApiSuccessResponse<EventItem[]>>(
    "/admin/events",
    {
      params: { page, page_size: pageSize },
      signal,
    },
  );
  return {
    items: response.data.data,
    meta: response.data.meta ?? DEFAULT_META,
  };
}

export async function createEvent(payload: EventCreatePayload): Promise<EventItem> {
  const response = await apiClient.post<ApiSuccessResponse<EventItem>>(
    "/events",
    payload,
  );
  return response.data.data;
}

export async function updateEvent(
  eventId: string,
  payload: EventUpdatePayload,
): Promise<EventItem> {
  const response = await apiClient.put<ApiSuccessResponse<EventItem>>(
    `/events/${encodeURIComponent(eventId)}`,
    payload,
  );
  return response.data.data;
}

export async function deleteEvent(eventId: string): Promise<void> {
  await apiClient.delete(`/events/${encodeURIComponent(eventId)}`);
}

export async function addEventSeats(
  eventId: string,
  seats: number,
): Promise<AddSeatsResult> {
  const response = await apiClient.post<ApiSuccessResponse<AddSeatsResult>>(
    `/events/${encodeURIComponent(eventId)}/add-seats`,
    { seats },
  );
  return response.data.data;
}

export async function uploadEventImage(
  file: File,
  onProgress?: (percentage: number) => void,
): Promise<MediaUploadResult> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await apiClient.post<ApiSuccessResponse<MediaUploadResult>>(
    "/uploads/event-images",
    formData,
    {
      timeout: 30_000,
      onUploadProgress: (progressEvent) => {
        if (progressEvent.total && onProgress) {
          onProgress(Math.min(100, Math.round((progressEvent.loaded / progressEvent.total) * 100)));
        }
      },
    },
  );
  return response.data.data;
}

export async function removeEventImage(eventId: string): Promise<EventItem> {
  const response = await apiClient.delete<ApiSuccessResponse<EventItem>>(
    `/events/${encodeURIComponent(eventId)}/image`,
  );
  return response.data.data;
}
