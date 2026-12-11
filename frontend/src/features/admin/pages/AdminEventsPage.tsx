import { Calendar, Edit3, Plus, PlusCircle, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { Alert } from "../../../components/feedback/Alert";
import { EmptyState } from "../../../components/feedback/EmptyState";
import { ErrorState } from "../../../components/feedback/ErrorState";
import { PageHeader } from "../../../components/feedback/PageHeader";
import { Pagination } from "../../../components/feedback/Pagination";
import { Badge } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Dialog } from "../../../components/ui/Dialog";
import { Input } from "../../../components/ui/Input";
import { Skeleton } from "../../../components/ui/Skeleton";
import { ROUTES } from "../../../routes/paths";
import { useUiStore } from "../../../stores/ui.store";
import type { PaginationMeta } from "../../../types/api";
import type { EventItem } from "../../../types/event";
import { normalizeApiError } from "../../../utils/errors";
import {
  formatCategoryLabel,
  formatCurrency,
  formatEventDateTime,
} from "../../../utils/formatters";
import {
  addEventSeats,
  deleteEvent,
  listAdminEvents,
} from "../../events/services/events.service";

export function AdminEventsPage() {
  const addToast = useUiStore((state) => state.addToast);

  const [events, setEvents] = useState<EventItem[]>([]);
  const [meta, setMeta] = useState<PaginationMeta>({
    page: 1,
    page_size: 12,
    total_items: 0,
    total_pages: 0,
  });
  const [page, setPage] = useState(1);
  const [filterText, setFilterText] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [seatsTarget, setSeatsTarget] = useState<EventItem | null>(null);
  const [additionalSeats, setAdditionalSeats] = useState("10");
  const [seatsError, setSeatsError] = useState<string | null>(null);
  const [isAddingSeats, setIsAddingSeats] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState<EventItem | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const loadEvents = useCallback(async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const result = await listAdminEvents(page, 12);
      setEvents(result.items);
      setMeta(result.meta);
    } catch (error) {
      setErrorMessage(normalizeApiError(error).message);
    } finally {
      setIsLoading(false);
    }
  }, [page]);

  useEffect(() => {
    void loadEvents();
  }, [loadEvents]);

  const displayedEvents = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return events;
    return events.filter(
      (item) =>
        item.name.toLowerCase().includes(q) ||
        item.event_code.toLowerCase().includes(q) ||
        item.venue.toLowerCase().includes(q),
    );
  }, [events, filterText]);

  const handleAddSeatsSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!seatsTarget || isAddingSeats) return;

    const trimmed = additionalSeats.trim();
    if (!/^\d+$/.test(trimmed) || Number(trimmed) < 1) {
      setSeatsError("Enter a whole number of at least 1 seat.");
      return;
    }
    const seats = Number(trimmed);
    setSeatsError(null);
    setIsAddingSeats(true);
    try {
      const updated = await addEventSeats(seatsTarget.id, seats);
      setEvents((prev) =>
        prev.map((item) =>
          item.id === updated.event_id
            ? {
                ...item,
                seats_available: updated.seats_available,
                total_capacity: updated.total_capacity,
                status:
                  item.status === "sold_out" && updated.seats_available > 0
                    ? "upcoming"
                    : item.status,
                is_bookable: item.status !== "started" && updated.seats_available > 0,
              }
            : item,
        ),
      );
      addToast({
        kind: "success",
        title: "Seats added",
        description: `${updated.seats_added} seats added to ${seatsTarget.name}.`,
      });
      setSeatsTarget(null);
    } catch (error) {
      setSeatsError(normalizeApiError(error).message);
    } finally {
      setIsAddingSeats(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget || isDeleting) return;
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await deleteEvent(deleteTarget.id);
      setEvents((prev) => prev.filter((item) => item.id !== deleteTarget.id));
      addToast({
        kind: "success",
        title: "Event deleted",
        description: `${deleteTarget.name} has been removed.`,
      });
      setDeleteTarget(null);
    } catch (error) {
      setDeleteError(normalizeApiError(error).message);
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Manage Events"
        description="Inspect inventory, update event details, add seats, or remove events with zero confirmed bookings."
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

      <div className="max-w-sm">
        <Input
          label="Filter loaded events"
          type="search"
          placeholder="Search code, title, or venue"
          value={filterText}
          onChange={(e) => setFilterText(e.target.value)}
        />
      </div>

      {isLoading ? (
        <div className="space-y-3">
          <Skeleton className="h-16 rounded-xl" />
          <Skeleton className="h-16 rounded-xl" />
          <Skeleton className="h-16 rounded-xl" />
        </div>
      ) : errorMessage ? (
        <ErrorState
          title="Could not load admin events"
          message={errorMessage}
          onRetry={() => void loadEvents()}
        />
      ) : displayedEvents.length === 0 ? (
        <EmptyState
          icon={<Calendar className="h-6 w-6" aria-hidden="true" />}
          title="No events found"
          description="Create an event to start accepting ticket bookings."
          action={
            <Link
              to={ROUTES.createEvent}
              className="inline-flex items-center rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
            >
              Create event
            </Link>
          }
        />
      ) : (
        <>
          <div className="hidden overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs md:block">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
                <tr>
                  <th scope="col" className="px-4 py-3">
                    Event
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Schedule (IST)
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Price
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Seats (Avail / Cap)
                  </th>
                  <th scope="col" className="px-4 py-3 text-right">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {displayedEvents.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3.5">
                      <p className="font-semibold text-slate-900">{item.name}</p>
                      <p className="text-xs text-slate-500">
                        <span className="font-mono">{item.event_code}</span> ·{" "}
                        {formatCategoryLabel(item.category)} · {item.venue}
                      </p>
                    </td>
                    <td className="px-4 py-3.5 whitespace-nowrap text-slate-700">
                      {formatEventDateTime(item.event_datetime)}
                    </td>
                    <td className="px-4 py-3.5 whitespace-nowrap font-medium text-slate-900">
                      {formatCurrency(item.ticket_price)}
                    </td>
                    <td className="px-4 py-3.5 whitespace-nowrap">
                      <Badge
                        tone={
                          item.status === "upcoming"
                            ? "success"
                            : item.status === "sold_out"
                              ? "warning"
                              : "neutral"
                        }
                      >
                        {item.seats_available} / {item.total_capacity}
                      </Badge>
                    </td>
                    <td className="px-4 py-3.5 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-2">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            setSeatsTarget(item);
                            setAdditionalSeats("10");
                            setSeatsError(null);
                          }}
                          leftIcon={<Plus className="h-3.5 w-3.5" aria-hidden="true" />}
                        >
                          Add seats
                        </Button>
                        <Link
                          to={ROUTES.editEvent(item.id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-50"
                        >
                          <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Edit</span>
                        </Link>
                        <Button
                          variant="danger"
                          size="sm"
                          onClick={() => {
                            setDeleteTarget(item);
                            setDeleteError(null);
                          }}
                          leftIcon={<Trash2 className="h-3.5 w-3.5" aria-hidden="true" />}
                        >
                          Delete
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="space-y-3 md:hidden">
            {displayedEvents.map((item) => (
              <div
                key={item.id}
                className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-semibold text-slate-900">{item.name}</p>
                    <p className="font-mono text-xs text-slate-500">{item.event_code}</p>
                  </div>
                  <Badge tone={item.is_bookable ? "success" : "neutral"}>
                    {item.seats_available} / {item.total_capacity}
                  </Badge>
                </div>
                <p className="text-xs text-slate-600">
                  {formatEventDateTime(item.event_datetime)} · {formatCurrency(item.ticket_price)}
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setSeatsTarget(item);
                      setAdditionalSeats("10");
                      setSeatsError(null);
                    }}
                  >
                    Add seats
                  </Button>
                  <Link
                    to={ROUTES.editEvent(item.id)}
                    className="inline-flex items-center rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-800"
                  >
                    Edit
                  </Link>
                  <Button
                    variant="danger"
                    size="sm"
                    onClick={() => {
                      setDeleteTarget(item);
                      setDeleteError(null);
                    }}
                  >
                    Delete
                  </Button>
                </div>
              </div>
            ))}
          </div>

          <Pagination
            page={meta.page}
            totalPages={meta.total_pages}
            totalItems={meta.total_items}
            onPageChange={(nextPage) => setPage(nextPage)}
          />
        </>
      )}

      <Dialog
        isOpen={Boolean(seatsTarget)}
        onClose={() => {
          if (!isAddingSeats) setSeatsTarget(null);
        }}
        title="Add seats to event"
        description={
          seatsTarget
            ? `${seatsTarget.name} currently has ${seatsTarget.seats_available} seats available.`
            : undefined
        }
      >
        <form noValidate onSubmit={handleAddSeatsSubmit} className="space-y-4">
          {seatsError ? <Alert tone="error">{seatsError}</Alert> : null}
          <Input
            label="Additional seats"
            type="number"
            min={1}
            step={1}
            required
            value={additionalSeats}
            onChange={(e) => {
              setAdditionalSeats(e.target.value);
              setSeatsError(null);
            }}
          />
          <div className="flex justify-end gap-2.5">
            <Button
              variant="outline"
              onClick={() => setSeatsTarget(null)}
              disabled={isAddingSeats}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              isLoading={isAddingSeats}
              loadingText="Adding seats..."
            >
              Confirm add seats
            </Button>
          </div>
        </form>
      </Dialog>

      <Dialog
        isOpen={Boolean(deleteTarget)}
        onClose={() => {
          if (!isDeleting) setDeleteTarget(null);
        }}
        title="Delete event"
        description="Events with confirmed bookings cannot be deleted to protect customer tickets."
      >
        {deleteTarget ? (
          <div className="space-y-4">
            {deleteError ? <Alert tone="error">{deleteError}</Alert> : null}
            <p className="text-sm text-slate-700">
              Delete <span className="font-semibold">{deleteTarget.name}</span> (
              <span className="font-mono">{deleteTarget.event_code}</span>)?
            </p>
            <div className="flex justify-end gap-2.5">
              <Button
                variant="outline"
                onClick={() => setDeleteTarget(null)}
                disabled={isDeleting}
              >
                Cancel
              </Button>
              <Button
                variant="danger"
                isLoading={isDeleting}
                loadingText="Deleting..."
                onClick={() => void handleConfirmDelete()}
              >
                Confirm delete
              </Button>
            </div>
          </div>
        ) : null}
      </Dialog>
    </div>
  );
}
