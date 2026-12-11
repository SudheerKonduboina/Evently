export interface PaginationMeta {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
}

export interface ApiSuccessResponse<T> {
  success: true;
  message: string | null;
  data: T;
  meta: PaginationMeta | null;
}

export interface ErrorDetailItem {
  field?: string | null;
  message: string;
  code?: string | null;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  details: ErrorDetailItem[];
  request_id?: string | null;
}

export interface ApiErrorResponse {
  success: false;
  error: ApiErrorBody;
}
