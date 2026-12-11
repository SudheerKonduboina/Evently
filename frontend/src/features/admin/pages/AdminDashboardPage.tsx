import { CalendarCog, PlusCircle, QrCode } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ErrorState } from "../../../components/feedback/ErrorState";
import { PageHeader } from "../../../components/feedback/PageHeader";
import { Badge } from "../../../components/ui/Badge";
import { Card } from "../../../components/ui/Card";
import { Skeleton } from "../../../components/ui/Skeleton";
import { ROUTES } from "../../../routes/paths";
import type { EventItem } from "../../../types/event";
import { normalizeApiError } from "../../../utils/errors";
import { formatCurrency, formatEventDateTime } from "../../../utils/formatters";
import { listAdminEvents } from "../../events/services/events.service";

export function AdminDashboardPage() {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [totalEvents, setTotalEvents] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const result = await listAdminEvents(1, 12);
      setEvents(result.items);
      setTotalEvents(result.meta.total_items);
    } catch (error) {
      setErrorMessage(normalizeApiError(error).message);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const activeBookableOnPage = events.filter((e) => e.is_bookable).length;
  const soldOutOnPage = events.filter((e) => e.status === "sold_out").length;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Administrator Dashboard"
        description="Manage events, seat allocations, cover media, and ticket verification."
        actions={
          <Link
            to={ROUTES.createEvent}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
          >
            <PlusCircle className="h-4 w-4" aria-hidden="true" />
            Create event
          </Link>
        }
      />

      {isLoading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
        </div>
      ) : errorMessage ? (
        <ErrorState
          title="Could not load admin dashboard"
          message={errorMessage}
          onRetry={() => void loadDashboard()}
        />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <Card className="p-5">
              <p className="text-xs font-medium uppercase text-slate-500">
                Total active events
              </p>
              <p className="mt-1 text-3xl font-bold text-slate-900">{totalEvents}</p>
            </Card>
            <Card className="p-5">
              <p className="text-xs font-medium uppercase text-slate-500">
                Open for booking (page)
              </p>
              <p className="mt-1 text-3xl font-bold text-green-700">
                {activeBookableOnPage}
              </p>
            </Card>
            <Card className="p-5">
              <p className="text-xs font-medium uppercase text-slate-500">
                Sold out (page)
              </p>
              <p className="mt-1 text-3xl font-bold text-amber-700">{soldOutOnPage}</p>
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <Link
              to={ROUTES.adminEvents}
              className="rounded-xl border border-slate-200 bg-white p-5 transition-colors hover:border-indigo-300"
            >
              <CalendarCog className="h-6 w-6 text-indigo-600" aria-hidden="true" />
              <h2 className="mt-3 text-base font-semibold text-slate-900">
                Manage Events &amp; Seats
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Edit details, add seat capacity, or remove inactive events.
              </p>
            </Link>

            <Link
              to={ROUTES.createEvent}
              className="rounded-xl border border-slate-200 bg-white p-5 transition-colors hover:border-indigo-300"
            >
              <PlusCircle className="h-6 w-6 text-indigo-600" aria-hidden="true" />
              <h2 className="mt-3 text-base font-semibold text-slate-900">
                Publish New Event
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Create an upcoming event with pricing, schedule, and cover image.
              </p>
            </Link>

            <Link
              to={ROUTES.verifyTickets}
              className="rounded-xl border border-slate-200 bg-white p-5 transition-colors hover:border-indigo-300"
            >
              <QrCode className="h-6 w-6 text-indigo-600" aria-hidden="true" />
              <h2 className="mt-3 text-base font-semibold text-slate-900">
                Verify QR Ticket
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Validate signed customer QR ticket tokens against live bookings.
              </p>
            </Link>
          </div>

          {events.length > 0 ? (
            <Card className="p-5">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-base font-semibold text-slate-900">
                  Recent events inventory
                </h2>
                <Link
                  to={ROUTES.adminEvents}
                  className="text-sm font-medium text-indigo-600 hover:text-indigo-700"
                >
                  View all
                </Link>
              </div>
              <div className="divide-y divide-slate-100">
                {events.slice(0, 5).map((item) => (
                  <div
                    key={item.id}
                    className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm"
                  >
                    <div>
                      <p className="font-semibold text-slate-900">{item.name}</p>
                      <p className="text-xs text-slate-500">
                        {item.event_code} · {formatEventDateTime(item.event_datetime)}
                      </p>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="font-medium text-slate-700">
                        {formatCurrency(item.ticket_price)}
                      </span>
                      <Badge tone={item.is_bookable ? "success" : "neutral"}>
                        {item.seats_available} / {item.total_capacity}
                      </Badge>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          ) : null}
        </>
      )}
    </div>
  );
}
