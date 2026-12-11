import { ArrowLeft, Calendar, MapPin, Ticket, Users } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { Alert } from "../../../components/feedback/Alert";
import { ErrorState } from "../../../components/feedback/ErrorState";
import { Badge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Skeleton } from "../../../components/ui/Skeleton";
import { ROUTES } from "../../../routes/paths";
import { useAuthStore } from "../../../stores/auth.store";
import type { EventItem } from "../../../types/event";
import { normalizeApiError } from "../../../utils/errors";
import {
  formatCategoryLabel,
  formatCurrency,
  formatEventDateTime,
} from "../../../utils/formatters";
import { resolveMediaUrl } from "../../../utils/media";
import { BookEventDialog } from "../../bookings/components/BookEventDialog";
import { getEventById } from "../services/events.service";

export function EventDetailsPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const [event, setEvent] = useState<EventItem | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [imageError, setImageError] = useState(false);
  const [bookingDialogOpen, setBookingDialogOpen] = useState(false);
  const requestSeqRef = useRef(0);
  const abortControllerRef = useRef<AbortController | null>(null);

  const loadEvent = useCallback(
    async (options?: { silent?: boolean }) => {
      if (!eventId) {
        setErrorMessage("Event identifier is missing.");
        setIsLoading(false);
        return;
      }

      abortControllerRef.current?.abort();
      const controller = new AbortController();
      abortControllerRef.current = controller;
      const requestId = ++requestSeqRef.current;
      const epochAtStart = useAuthStore.getState().sessionEpoch;

      const silent = options?.silent ?? false;
      if (!silent) {
        setIsLoading(true);
        setErrorMessage(null);
      }
      try {
        const data = await getEventById(eventId, controller.signal);
        if (
          controller.signal.aborted ||
          requestId !== requestSeqRef.current ||
          useAuthStore.getState().sessionEpoch !== epochAtStart
        ) {
          return;
        }
        setEvent(data);
        setImageError(false);
      } catch (error) {
        if (
          controller.signal.aborted ||
          requestId !== requestSeqRef.current ||
          useAuthStore.getState().sessionEpoch !== epochAtStart
        ) {
          return;
        }
        if (!silent) {
          setErrorMessage(normalizeApiError(error).message);
        }
      } finally {
        if (requestId === requestSeqRef.current && !silent) {
          setIsLoading(false);
        }
      }
    },
    [eventId],
  );

  useEffect(() => {
    void loadEvent();
    return () => {
      abortControllerRef.current?.abort();
    };
  }, [loadEvent]);

  if (isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-72 w-full rounded-2xl" />
        <Skeleton className="h-32 w-full rounded-2xl" />
      </div>
    );
  }

  if (errorMessage || !event) {
    return (
      <div className="space-y-4">
        <Link
          to={ROUTES.events}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 hover:text-indigo-700"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to upcoming events
        </Link>
        <ErrorState
          title="Event unavailable"
          message={errorMessage ?? "Event could not be found."}
          onRetry={() => void loadEvent()}
        />
      </div>
    );
  }

  const coverUrl = resolveMediaUrl(event.image_url ?? event.thumbnail_url);

  return (
    <div className="space-y-6">
      <Link
        to={ROUTES.events}
        className="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 hover:text-indigo-700"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Back to upcoming events
      </Link>

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
            <div className="aspect-[16/9] w-full bg-slate-100">
              {coverUrl && !imageError ? (
                <img
                  src={coverUrl}
                  alt={event.name}
                  onError={() => setImageError(true)}
                  className="h-full w-full object-cover"
                />
              ) : (
                <div className="flex h-full w-full items-center justify-center bg-gradient-to-br from-indigo-50 to-slate-100 text-indigo-600">
                  <Ticket className="h-12 w-12" aria-hidden="true" />
                </div>
              )}
            </div>

            <div className="space-y-4 p-6">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="primary">{formatCategoryLabel(event.category)}</Badge>
                <span className="font-mono text-xs font-semibold text-slate-500">
                  {event.event_code}
                </span>
              </div>

              <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
                {event.name}
              </h1>

              <div className="grid grid-cols-1 gap-3 border-t border-slate-100 pt-4 text-sm text-slate-700 sm:grid-cols-2">
                <div className="flex items-start gap-2.5">
                  <Calendar className="mt-0.5 h-4 w-4 text-indigo-600" aria-hidden="true" />
                  <div>
                    <p className="text-xs font-medium uppercase text-slate-500">
                      Date &amp; time (IST)
                    </p>
                    <p className="font-medium text-slate-900">
                      {formatEventDateTime(event.event_datetime)}
                    </p>
                  </div>
                </div>
                <div className="flex items-start gap-2.5">
                  <MapPin className="mt-0.5 h-4 w-4 text-indigo-600" aria-hidden="true" />
                  <div>
                    <p className="text-xs font-medium uppercase text-slate-500">Venue</p>
                    <p className="font-medium text-slate-900">{event.venue}</p>
                  </div>
                </div>
              </div>

              {event.description ? (
                <div className="border-t border-slate-100 pt-4">
                  <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-700">
                    About this event
                  </h2>
                  <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-600">
                    {event.description}
                  </p>
                </div>
              ) : null}
            </div>
          </div>
        </div>

        <div>
          <Card className="sticky top-24 space-y-5 p-6">
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                Ticket price
              </p>
              <p className="mt-1 text-3xl font-bold text-slate-900">
                {formatCurrency(event.ticket_price)}
              </p>
            </div>

            <div className="flex items-center justify-between rounded-xl bg-slate-50 px-4 py-3 text-sm">
              <span className="inline-flex items-center gap-2 text-slate-700">
                <Users className="h-4 w-4 text-slate-500" aria-hidden="true" />
                Seats available
              </span>
              <span className="font-semibold text-slate-900">
                {event.seats_available} / {event.total_capacity}
              </span>
            </div>

            {!event.is_bookable ? (
              <Alert tone={event.status === "sold_out" ? "warning" : "info"}>
                {event.status === "sold_out"
                  ? "This event is currently sold out."
                  : "This event has already started and is no longer open for booking."}
              </Alert>
            ) : null}

            <Button
              className="w-full"
              size="lg"
              disabled={!event.is_bookable}
              onClick={() => setBookingDialogOpen(true)}
            >
              {event.is_bookable ? "Book tickets" : "Booking unavailable"}
            </Button>
          </Card>
        </div>
      </div>

      <BookEventDialog
        event={event}
        isOpen={bookingDialogOpen}
        onClose={() => setBookingDialogOpen(false)}
        onBooked={() => void loadEvent({ silent: true })}
      />
    </div>
  );
}
