import { ArrowLeft, Calendar, Download, MapPin } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ErrorState } from "../../../components/feedback/ErrorState";
import { Badge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Skeleton } from "../../../components/ui/Skeleton";
import { ROUTES } from "../../../routes/paths";
import { useUiStore } from "../../../stores/ui.store";
import type { BookingItem } from "../../../types/booking";
import { normalizeApiError } from "../../../utils/errors";
import { formatCurrency, formatEventDateTime } from "../../../utils/formatters";
import {
  downloadBookingTicketPdf,
  getBookingById,
} from "../services/bookings.service";

export function BookingDetailsPage() {
  const { bookingId } = useParams<{ bookingId: string }>();
  const addToast = useUiStore((state) => state.addToast);
  const [booking, setBooking] = useState<BookingItem | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isDownloading, setIsDownloading] = useState(false);

  const loadBooking = useCallback(async () => {
    if (!bookingId) {
      setErrorMessage("Booking identifier is missing.");
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const data = await getBookingById(bookingId);
      setBooking(data);
    } catch (error) {
      setErrorMessage(normalizeApiError(error).message);
    } finally {
      setIsLoading(false);
    }
  }, [bookingId]);

  useEffect(() => {
    void loadBooking();
  }, [loadBooking]);

  const handleDownload = async () => {
    if (!booking) return;
    setIsDownloading(true);
    try {
      await downloadBookingTicketPdf(booking.id, booking.booking_reference);
    } catch (error) {
      addToast({
        kind: "error",
        title: "Download failed",
        description: normalizeApiError(error).message,
      });
    } finally {
      setIsDownloading(false);
    }
  };

  if (isLoading) {
    return <Skeleton className="h-64 w-full rounded-2xl" />;
  }

  if (errorMessage || !booking) {
    return (
      <div className="space-y-4">
        <Link
          to={ROUTES.bookings}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 hover:text-indigo-700"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to My Bookings
        </Link>
        <ErrorState
          title="Booking unavailable"
          message={errorMessage ?? "Booking could not be found."}
          onRetry={() => void loadBooking()}
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Link
        to={ROUTES.bookings}
        className="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 hover:text-indigo-700"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Back to My Bookings
      </Link>

      <Card className="space-y-6 p-6">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4">
          <div>
            <div className="flex items-center gap-2.5">
              <Badge tone={booking.status === "confirmed" ? "success" : "neutral"}>
                {booking.status === "confirmed" ? "Confirmed" : "Cancelled"}
              </Badge>
              <span className="font-mono text-xs font-semibold text-slate-600">
                {booking.booking_reference}
              </span>
            </div>
            <h1 className="mt-2 text-2xl font-bold text-slate-900">
              {booking.event_name}
            </h1>
          </div>

          {booking.can_download_ticket ? (
            <Button
              isLoading={isDownloading}
              loadingText="Downloading..."
              onClick={() => void handleDownload()}
              leftIcon={<Download className="h-4 w-4" aria-hidden="true" />}
            >
              Download PDF ticket
            </Button>
          ) : null}
        </div>

        <dl className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt className="text-xs font-medium uppercase text-slate-500">Event schedule</dt>
            <dd className="mt-1 flex items-center gap-1.5 font-medium text-slate-900">
              <Calendar className="h-4 w-4 text-indigo-600" aria-hidden="true" />
              {formatEventDateTime(booking.event_datetime)}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase text-slate-500">Venue</dt>
            <dd className="mt-1 flex items-center gap-1.5 font-medium text-slate-900">
              <MapPin className="h-4 w-4 text-indigo-600" aria-hidden="true" />
              {booking.event_venue}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase text-slate-500">Tickets</dt>
            <dd className="mt-1 font-semibold text-slate-900">
              {booking.tickets} × {formatCurrency(booking.unit_price, booking.currency)}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase text-slate-500">Total paid</dt>
            <dd className="mt-1 text-lg font-bold text-slate-900">
              {formatCurrency(booking.total_price, booking.currency)}
            </dd>
          </div>
        </dl>
      </Card>
    </div>
  );
}
