import {
  Calendar,
  Copy,
  Download,
  MapPin,
  Search,
  Ticket,
  XCircle,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { EmptyState } from "../../../components/feedback/EmptyState";
import { ErrorState } from "../../../components/feedback/ErrorState";
import { PageHeader } from "../../../components/feedback/PageHeader";
import { Pagination } from "../../../components/feedback/Pagination";
import { Badge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Dialog } from "../../../components/ui/Dialog";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import { Skeleton } from "../../../components/ui/Skeleton";
import { ROUTES } from "../../../routes/paths";
import { useUiStore } from "../../../stores/ui.store";
import type { PaginationMeta } from "../../../types/api";
import type { BookingItem, BookingStatus } from "../../../types/booking";
import { normalizeApiError } from "../../../utils/errors";
import { formatCurrency, formatEventDateTime } from "../../../utils/formatters";
import {
  cancelBooking,
  downloadBookingTicketPdf,
  getMyBookings,
} from "../services/bookings.service";

export function MyBookingsPage() {
  const addToast = useUiStore((state) => state.addToast);

  const [bookings, setBookings] = useState<BookingItem[]>([]);
  const [meta, setMeta] = useState<PaginationMeta>({
    page: 1,
    page_size: 12,
    total_items: 0,
    total_pages: 0,
  });
  const [statusFilter, setStatusFilter] = useState<BookingStatus | "">("");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const [searchTerm, setSearchTerm] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [bookingToCancel, setBookingToCancel] = useState<BookingItem | null>(null);
  const [isCancelling, setIsCancelling] = useState(false);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);

  const loadBookings = useCallback(async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const result = await getMyBookings({
        status: statusFilter,
        sort_order: sortOrder,
        page,
        page_size: 12,
      });
      setBookings(result.items);
      setMeta(result.meta);
    } catch (error) {
      setErrorMessage(normalizeApiError(error).message);
    } finally {
      setIsLoading(false);
    }
  }, [statusFilter, sortOrder, page]);

  useEffect(() => {
    void loadBookings();
  }, [loadBookings]);

  const filteredBookings = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();
    if (!query) {
      return bookings;
    }
    return bookings.filter(
      (booking) =>
        booking.booking_reference.toLowerCase().includes(query) ||
        booking.event_name.toLowerCase().includes(query) ||
        booking.event_venue.toLowerCase().includes(query),
    );
  }, [bookings, searchTerm]);

  const pageConfirmedCount = useMemo(
    () => bookings.filter((b) => b.status === "confirmed").length,
    [bookings],
  );
  const pageCancelledCount = useMemo(
    () => bookings.filter((b) => b.status === "cancelled").length,
    [bookings],
  );

  const handleConfirmCancel = async () => {
    if (!bookingToCancel || isCancelling) {
      return;
    }
    setIsCancelling(true);
    try {
      const result = await cancelBooking(bookingToCancel.id);
      setBookings((prev) =>
        prev.map((item) =>
          item.id === result.id
            ? {
                ...item,
                status: result.status,
                cancelled_at: result.cancelled_at,
                can_cancel: false,
                can_download_ticket: false,
                ticket_download_url: null,
              }
            : item,
        ),
      );
      addToast({
        kind: "success",
        title: "Booking cancelled",
        description: `${result.tickets_restored} ${
          result.tickets_restored === 1 ? "seat" : "seats"
        } restored for ${bookingToCancel.event_name}.`,
      });
      setBookingToCancel(null);
    } catch (error) {
      addToast({
        kind: "error",
        title: "Cancellation failed",
        description: normalizeApiError(error).message,
      });
    } finally {
      setIsCancelling(false);
    }
  };

  const handleDownloadTicket = async (booking: BookingItem) => {
    setDownloadingId(booking.id);
    try {
      await downloadBookingTicketPdf(booking.id, booking.booking_reference);
    } catch (error) {
      addToast({
        kind: "error",
        title: "Download failed",
        description: normalizeApiError(error).message,
      });
    } finally {
      setDownloadingId(null);
    }
  };

  const handleCopyReference = async (reference: string) => {
    try {
      await navigator.clipboard?.writeText(reference);
      addToast({
        kind: "info",
        title: "Reference copied",
        description: reference,
      });
    } catch {
      // Clipboard API unavailable in headless contexts.
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="My Bookings"
        description="Manage your reserved tickets, download QR-enabled PDF passes, or cancel before the event starts."
        actions={
          <Link
            to={ROUTES.events}
            className="inline-flex items-center rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Browse events
          </Link>
        }
      />

      {!isLoading && !errorMessage ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Card className="p-4">
            <p className="text-xs font-medium uppercase text-slate-500">Total bookings</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{meta.total_items}</p>
          </Card>
          <Card className="p-4">
            <p className="text-xs font-medium uppercase text-slate-500">
              Confirmed (this page)
            </p>
            <p className="mt-1 text-2xl font-bold text-green-700">{pageConfirmedCount}</p>
          </Card>
          <Card className="p-4">
            <p className="text-xs font-medium uppercase text-slate-500">
              Cancelled (this page)
            </p>
            <p className="mt-1 text-2xl font-bold text-slate-700">{pageCancelledCount}</p>
          </Card>
        </div>
      ) : null}

      <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Booking status filter">
          {(
            [
              { value: "", label: "All" },
              { value: "confirmed", label: "Confirmed" },
              { value: "cancelled", label: "Cancelled" },
            ] as const
          ).map((tab) => (
            <button
              key={tab.label}
              type="button"
              onClick={() => {
                setStatusFilter(tab.value);
                setPage(1);
              }}
              className={`rounded-lg px-3.5 py-2 text-sm font-medium transition-colors ${
                statusFilter === tab.value
                  ? "bg-indigo-600 text-white"
                  : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="w-full sm:w-60">
            <Input
              label="Filter displayed bookings"
              type="search"
              placeholder="Reference, event, or venue"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>
          <div className="w-full sm:w-44">
            <Select
              label="Sort"
              value={sortOrder}
              onChange={(e) => {
                setSortOrder(e.target.value as "asc" | "desc");
                setPage(1);
              }}
              options={[
                { value: "desc", label: "Newest first" },
                { value: "asc", label: "Oldest first" },
              ]}
            />
          </div>
        </div>
      </div>

      {isLoading ? (
        <div className="space-y-4">
          {Array.from({ length: 3 }).map((_, idx) => (
            <Skeleton key={idx} className="h-36 w-full rounded-xl" />
          ))}
        </div>
      ) : errorMessage ? (
        <ErrorState
          title="Could not load bookings"
          message={errorMessage}
          onRetry={() => void loadBookings()}
        />
      ) : filteredBookings.length === 0 ? (
        <EmptyState
          icon={
            searchTerm ? (
              <Search className="h-6 w-6" aria-hidden="true" />
            ) : (
              <Ticket className="h-6 w-6" aria-hidden="true" />
            )
          }
          title={searchTerm ? "No matching bookings" : "No bookings yet"}
          description={
            searchTerm
              ? "Try a different booking reference or event name."
              : "Reserve tickets for an upcoming event to see them here."
          }
          action={
            <Link
              to={ROUTES.events}
              className="inline-flex items-center rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
            >
              Explore events
            </Link>
          }
        />
      ) : (
        <div className="space-y-4">
          {filteredBookings.map((booking) => (
            <Card key={booking.id} className="p-5">
              <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <Badge tone={booking.status === "confirmed" ? "success" : "neutral"}>
                      {booking.status === "confirmed" ? "Confirmed" : "Cancelled"}
                    </Badge>
                    <button
                      type="button"
                      onClick={() => void handleCopyReference(booking.booking_reference)}
                      className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-800 hover:bg-slate-200"
                    >
                      <span>{booking.booking_reference}</span>
                      <Copy className="h-3 w-3" aria-hidden="true" />
                    </button>
                    {booking.event_has_started ? (
                      <Badge tone="info">Event started</Badge>
                    ) : null}
                  </div>

                  <h2 className="text-lg font-semibold text-slate-900">
                    <Link
                      to={ROUTES.bookingDetails(booking.id)}
                      className="hover:text-indigo-600"
                    >
                      {booking.event_name}
                    </Link>
                  </h2>

                  <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-slate-600">
                    <span className="inline-flex items-center gap-1.5">
                      <Calendar className="h-4 w-4 text-slate-400" aria-hidden="true" />
                      {formatEventDateTime(booking.event_datetime)}
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <MapPin className="h-4 w-4 text-slate-400" aria-hidden="true" />
                      {booking.event_venue}
                    </span>
                  </div>
                </div>

                <div className="flex flex-col items-start gap-3 border-t border-slate-100 pt-4 lg:items-end lg:border-t-0 lg:pt-0">
                  <div className="lg:text-right">
                    <p className="text-xs text-slate-500">
                      {booking.tickets} {booking.tickets === 1 ? "ticket" : "tickets"} ×{" "}
                      {formatCurrency(booking.unit_price, booking.currency)}
                    </p>
                    <p className="text-lg font-bold text-slate-900">
                      {formatCurrency(booking.total_price, booking.currency)}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {booking.can_download_ticket ? (
                      <Button
                        variant="outline"
                        size="sm"
                        isLoading={downloadingId === booking.id}
                        loadingText="Downloading..."
                        onClick={() => void handleDownloadTicket(booking)}
                        leftIcon={<Download className="h-4 w-4" aria-hidden="true" />}
                      >
                        Download ticket
                      </Button>
                    ) : null}

                    {booking.can_cancel ? (
                      <Button
                        variant="danger"
                        size="sm"
                        onClick={() => setBookingToCancel(booking)}
                        leftIcon={<XCircle className="h-4 w-4" aria-hidden="true" />}
                      >
                        Cancel booking
                      </Button>
                    ) : null}
                  </div>
                </div>
              </div>
            </Card>
          ))}

          <Pagination
            page={meta.page}
            totalPages={meta.total_pages}
            totalItems={meta.total_items}
            onPageChange={(nextPage) => setPage(nextPage)}
          />
        </div>
      )}

      <Dialog
        isOpen={Boolean(bookingToCancel)}
        onClose={() => {
          if (!isCancelling) setBookingToCancel(null);
        }}
        title="Cancel booking"
        description="Cancelling restores your reserved seats immediately and invalidates your digital ticket."
      >
        {bookingToCancel ? (
          <div className="space-y-5">
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
              <p className="font-semibold text-slate-900">{bookingToCancel.event_name}</p>
              <p className="mt-1 font-mono text-xs text-slate-600">
                {bookingToCancel.booking_reference} · {bookingToCancel.tickets}{" "}
                {bookingToCancel.tickets === 1 ? "ticket" : "tickets"}
              </p>
            </div>

            <div className="flex justify-end gap-2.5">
              <Button
                variant="outline"
                onClick={() => setBookingToCancel(null)}
                disabled={isCancelling}
              >
                Keep booking
              </Button>
              <Button
                variant="danger"
                isLoading={isCancelling}
                loadingText="Cancelling..."
                onClick={() => void handleConfirmCancel()}
              >
                Confirm cancellation
              </Button>
            </div>
          </div>
        ) : null}
      </Dialog>
    </div>
  );
}
