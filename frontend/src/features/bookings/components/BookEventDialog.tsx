import { CheckCircle2, Download, Minus, Plus } from "lucide-react";
import { useEffect, useId, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { Alert } from "../../../components/feedback/Alert";
import { Button } from "../../../components/ui/Button";
import { Dialog } from "../../../components/ui/Dialog";
import { ROUTES } from "../../../routes/paths";
import { useUiStore } from "../../../stores/ui.store";
import type { BookingItem } from "../../../types/booking";
import type { EventItem } from "../../../types/event";
import { normalizeApiError } from "../../../utils/errors";
import { formatCurrency, formatEventDateTime } from "../../../utils/formatters";
import {
  createBooking,
  downloadBookingTicketPdf,
} from "../services/bookings.service";

interface BookEventDialogProps {
  event: EventItem | null;
  isOpen: boolean;
  onClose: () => void;
  onBooked?: (booking: BookingItem) => void;
}

function makeIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `bk-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function BookEventDialog({
  event,
  isOpen,
  onClose,
  onBooked,
}: BookEventDialogProps) {
  const quantityInputId = useId();
  const addToast = useUiStore((state) => state.addToast);

  const [rawQuantity, setRawQuantity] = useState("1");
  const [validationError, setValidationError] = useState<string | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [confirmedBooking, setConfirmedBooking] = useState<BookingItem | null>(null);
  const [isDownloadingPdf, setIsDownloadingPdf] = useState(false);
  const [idempotencyKey, setIdempotencyKey] = useState(makeIdempotencyKey);
  const [uncertainOutcome, setUncertainOutcome] = useState(false);

  const eventId = event?.id;

  useEffect(() => {
    if (isOpen && eventId) {
      setRawQuantity("1");
      setValidationError(null);
      setServerError(null);
      setIsSubmitting(false);
      setConfirmedBooking(null);
      setIdempotencyKey(makeIdempotencyKey());
      setUncertainOutcome(false);
    }
  }, [isOpen, eventId]);

  if (!event) {
    return null;
  }

  const parsedQty = Number(rawQuantity);
  const isValidPreviewQty =
    Number.isInteger(parsedQty) &&
    parsedQty >= 1 &&
    parsedQty <= event.seats_available;
  const estimatedTotal = isValidPreviewQty
    ? parsedQty * Number(event.ticket_price)
    : 0;

  const validateQuantity = (raw: string): number | null => {
    const trimmed = raw.trim();
    if (!trimmed || !/^-?\d+$/.test(trimmed)) {
      setValidationError("Enter a whole number of tickets (at least 1).");
      return null;
    }
    const qty = Number(trimmed);
    if (qty < 1) {
      setValidationError("You must book at least 1 ticket.");
      return null;
    }
    if (qty > event.seats_available) {
      setValidationError(
        `Only ${event.seats_available} seats are currently available.`,
      );
      return null;
    }
    setValidationError(null);
    return qty;
  };

  const adjustQuantity = (delta: number) => {
    const current = Number.isInteger(parsedQty) && parsedQty >= 1 ? parsedQty : 1;
    const next = Math.max(1, Math.min(event.seats_available, current + delta));
    setRawQuantity(String(next));
    setValidationError(null);
    if (uncertainOutcome) {
      setUncertainOutcome(false);
      setIdempotencyKey(makeIdempotencyKey());
    }
  };

  const handleSubmit = async (submitEvent: FormEvent) => {
    submitEvent.preventDefault();
    if (isSubmitting) {
      return;
    }
    const validQty = validateQuantity(rawQuantity);
    if (validQty === null) {
      return;
    }

    setIsSubmitting(true);
    setServerError(null);
    setUncertainOutcome(false);
    try {
      const booking = await createBooking(event.id, validQty, idempotencyKey);
      setConfirmedBooking(booking);
      addToast({
        kind: "success",
        title: "Booking confirmed",
        description: `Reference ${booking.booking_reference} (${booking.tickets} tickets).`,
      });
      onBooked?.(booking);
    } catch (error) {
      const apiError = normalizeApiError(error);
      if (apiError.status === 0 || apiError.status >= 500) {
        // Keep the same Idempotency-Key so retrying an uncertain response never double-books.
        setUncertainOutcome(true);
        setServerError(
          "Confirmation could not be retrieved due to a connection interruption. Check My Bookings before retrying.",
        );
      } else {
        setUncertainOutcome(false);
        setServerError(apiError.message);
        setIdempotencyKey(makeIdempotencyKey());
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDownloadTicket = async () => {
    if (!confirmedBooking) {
      return;
    }
    setIsDownloadingPdf(true);
    try {
      await downloadBookingTicketPdf(
        confirmedBooking.id,
        confirmedBooking.booking_reference,
      );
    } catch (error) {
      addToast({
        kind: "error",
        title: "Ticket download failed",
        description: normalizeApiError(error).message,
      });
    } finally {
      setIsDownloadingPdf(false);
    }
  };

  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      title={confirmedBooking ? "Booking confirmed" : `Book tickets — ${event.name}`}
      description={
        confirmedBooking
          ? "Your seats have been reserved."
          : `${formatEventDateTime(event.event_datetime)} · ${event.venue}`
      }
    >
      {confirmedBooking ? (
        <div className="space-y-5">
          <div className="flex items-start gap-3 rounded-xl border border-green-200 bg-green-50 p-4 text-green-900">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div className="text-sm">
              <p className="font-semibold">Reservation completed</p>
              <p className="mt-0.5">
                Reference:{" "}
                <span className="font-mono font-bold">
                  {confirmedBooking.booking_reference}
                </span>
              </p>
            </div>
          </div>

          <dl className="grid grid-cols-2 gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
            <div>
              <dt className="text-xs text-slate-500">Tickets reserved</dt>
              <dd className="font-semibold text-slate-900">{confirmedBooking.tickets}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Authoritative total</dt>
              <dd className="font-semibold text-slate-900">
                {formatCurrency(confirmedBooking.total_price, confirmedBooking.currency)}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Status</dt>
              <dd className="font-semibold capitalize text-green-700">
                {confirmedBooking.status}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Event code</dt>
              <dd className="font-mono font-semibold text-slate-900">
                {confirmedBooking.event_code}
              </dd>
            </div>
          </dl>

          <div className="flex flex-col gap-2.5 sm:flex-row">
            {confirmedBooking.can_download_ticket ? (
              <Button
                className="flex-1"
                isLoading={isDownloadingPdf}
                loadingText="Preparing PDF..."
                onClick={() => void handleDownloadTicket()}
                leftIcon={<Download className="h-4 w-4" aria-hidden="true" />}
              >
                Download PDF ticket
              </Button>
            ) : null}
            <Link
              to={ROUTES.bookings}
              onClick={onClose}
              className="inline-flex flex-1 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
            >
              View My Bookings
            </Link>
          </div>
        </div>
      ) : (
        <form noValidate onSubmit={handleSubmit} className="space-y-5">
          {serverError ? (
            <Alert tone={uncertainOutcome ? "warning" : "error"}>
              <div className="space-y-2">
                <p>{serverError}</p>
                {uncertainOutcome ? (
                  <Link
                    to={ROUTES.bookings}
                    onClick={onClose}
                    className="inline-block font-semibold underline"
                  >
                    Open My Bookings
                  </Link>
                ) : null}
              </div>
            </Alert>
          ) : null}

          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Ticket price</span>
              <span className="font-semibold text-slate-900">
                {formatCurrency(event.ticket_price)}
              </span>
            </div>
            <div className="mt-1.5 flex items-center justify-between">
              <span className="text-slate-600">Available seats</span>
              <span className="font-semibold text-slate-900">
                {event.seats_available}
              </span>
            </div>
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor={quantityInputId}
              className="block text-sm font-medium text-slate-800"
            >
              Number of tickets
            </label>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                aria-label="Decrease ticket quantity"
                disabled={isSubmitting || parsedQty <= 1}
                onClick={() => adjustQuantity(-1)}
              >
                <Minus className="h-4 w-4" aria-hidden="true" />
              </Button>
              <input
                id={quantityInputId}
                type="number"
                min={1}
                max={event.seats_available}
                step={1}
                value={rawQuantity}
                onChange={(e) => {
                  setRawQuantity(e.target.value);
                  setValidationError(null);
                  if (uncertainOutcome) {
                    setUncertainOutcome(false);
                    setIdempotencyKey(makeIdempotencyKey());
                  }
                }}
                aria-invalid={validationError ? "true" : undefined}
                className="w-24 rounded-lg border border-slate-300 bg-white px-3 py-2 text-center text-sm font-semibold text-slate-900 focus:border-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-600/20"
              />
              <Button
                variant="outline"
                size="sm"
                aria-label="Increase ticket quantity"
                disabled={isSubmitting || parsedQty >= event.seats_available}
                onClick={() => adjustQuantity(1)}
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>
            {validationError ? (
              <p role="alert" className="text-xs font-medium text-red-700">
                {validationError}
              </p>
            ) : null}
          </div>

          <div className="flex items-center justify-between border-t border-slate-200 pt-4">
            <div>
              <p className="text-xs text-slate-500">Estimated total</p>
              <p className="text-xl font-bold text-slate-900">
                {formatCurrency(estimatedTotal)}
              </p>
            </div>
            <div className="flex items-center gap-2.5">
              <Button variant="outline" onClick={onClose} disabled={isSubmitting}>
                Cancel
              </Button>
              <Button
                type="submit"
                isLoading={isSubmitting}
                loadingText="Confirming..."
                disabled={!event.is_bookable || event.seats_available <= 0}
              >
                Confirm booking
              </Button>
            </div>
          </div>
        </form>
      )}
    </Dialog>
  );
}
