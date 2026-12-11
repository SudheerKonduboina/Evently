import { Filter, Search, SlidersHorizontal, Ticket, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { EmptyState } from "../../../components/feedback/EmptyState";
import { ErrorState } from "../../../components/feedback/ErrorState";
import { PageHeader } from "../../../components/feedback/PageHeader";
import { Pagination } from "../../../components/feedback/Pagination";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import { Skeleton } from "../../../components/ui/Skeleton";
import { useAuthStore } from "../../../stores/auth.store";
import type { PaginationMeta } from "../../../types/api";
import {
  EVENT_CATEGORIES,
  type EventCategory,
  type EventItem,
  type EventSearchParams,
  type EventSortField,
  type SortDirection,
} from "../../../types/event";
import { normalizeApiError } from "../../../utils/errors";
import { formatCategoryLabel } from "../../../utils/formatters";
import { BookEventDialog } from "../../bookings/components/BookEventDialog";
import { EventCard } from "../components/EventCard";
import { listUpcomingEvents, searchEvents } from "../services/events.service";

const CATEGORY_OPTIONS = EVENT_CATEGORIES.map((category) => ({
  value: category,
  label: formatCategoryLabel(category),
}));

const SORT_OPTIONS = [
  { value: "event_datetime:asc", label: "Soonest first" },
  { value: "event_datetime:desc", label: "Latest first" },
  { value: "ticket_price:asc", label: "Price: Low to high" },
  { value: "ticket_price:desc", label: "Price: High to low" },
  { value: "seats_available:desc", label: "Most seats available" },
];

const QUICK_CATEGORIES: Array<{ value: EventCategory | ""; label: string }> = [
  { value: "", label: "All categories" },
  { value: "concert", label: "Concert" },
  { value: "conference", label: "Conference" },
  { value: "technology", label: "Technology" },
  { value: "workshop", label: "Workshop" },
  { value: "sports", label: "Sports" },
];

function hasActiveFilters(params: EventSearchParams): boolean {
  return Boolean(
    params.name ||
      params.venue ||
      params.category ||
      params.date_from ||
      params.date_to ||
      params.min_price ||
      params.max_price,
  );
}

export function EventsDiscoveryPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const user = useAuthStore((state) => state.user);
  const [selectedEvent, setSelectedEvent] = useState<EventItem | null>(null);

  const committedFilters = useMemo<EventSearchParams>(() => {
    const sortBy = (searchParams.get("sort_by") as EventSortField | null) ?? "event_datetime";
    const sortOrder = (searchParams.get("sort_order") as SortDirection | null) ?? "asc";
    const rawPage = Number(searchParams.get("page") ?? "1");
    return {
      name: searchParams.get("name") ?? "",
      venue: searchParams.get("venue") ?? "",
      category: (searchParams.get("category") as EventCategory | null) ?? "",
      date_from: searchParams.get("date_from") ?? "",
      date_to: searchParams.get("date_to") ?? "",
      min_price: searchParams.get("min_price") ?? "",
      max_price: searchParams.get("max_price") ?? "",
      sort_by: sortBy,
      sort_order: sortOrder,
      page: Number.isFinite(rawPage) && rawPage > 0 ? rawPage : 1,
      page_size: 12,
    };
  }, [searchParams]);

  const [nameInput, setNameInput] = useState(committedFilters.name ?? "");
  const [venueInput, setVenueInput] = useState(committedFilters.venue ?? "");
  const [showFiltersMobile, setShowFiltersMobile] = useState(false);

  const [events, setEvents] = useState<EventItem[]>([]);
  const [meta, setMeta] = useState<PaginationMeta>({
    page: 1,
    page_size: 12,
    total_items: 0,
    total_pages: 0,
  });
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0);
  const requestSeqRef = useRef(0);
  const pendingParamsRef = useRef<URLSearchParams>(new URLSearchParams(searchParams));
  const lastDebouncedSyncRef = useRef<{ name: string; venue: string }>({
    name: committedFilters.name ?? "",
    venue: committedFilters.venue ?? "",
  });

  useEffect(() => {
    pendingParamsRef.current = new URLSearchParams(searchParams);
  }, [searchParams]);

  const commitSearchParams = useCallback(
    (mutator: (next: URLSearchParams) => void, replace = false) => {
      // Accumulate queued query mutations against a mutable ref so rapid same-tick updates do not overwrite each other.
      const next = new URLSearchParams(pendingParamsRef.current);
      mutator(next);
      pendingParamsRef.current = next;
      setSearchParams(next, replace ? { replace: true } : undefined);
    },
    [setSearchParams],
  );

  useEffect(() => {
    const urlName = committedFilters.name ?? "";
    const urlVenue = committedFilters.venue ?? "";
    if (urlName !== lastDebouncedSyncRef.current.name) {
      lastDebouncedSyncRef.current.name = urlName;
      setNameInput(urlName);
    }
    if (urlVenue !== lastDebouncedSyncRef.current.venue) {
      lastDebouncedSyncRef.current.venue = urlVenue;
      setVenueInput(urlVenue);
    }
  }, [committedFilters.name, committedFilters.venue]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      const trimmedName = nameInput.trim();
      const trimmedVenue = venueInput.trim();
      if (
        trimmedName === (committedFilters.name ?? "") &&
        trimmedVenue === (committedFilters.venue ?? "")
      ) {
        return;
      }
      lastDebouncedSyncRef.current = { name: trimmedName, venue: trimmedVenue };
      commitSearchParams((next) => {
        if (trimmedName) next.set("name", trimmedName);
        else next.delete("name");

        if (trimmedVenue) next.set("venue", trimmedVenue);
        else next.delete("venue");

        next.set("page", "1");
      }, true);
    }, 250);

    return () => window.clearTimeout(timer);
  }, [nameInput, venueInput, committedFilters.name, committedFilters.venue, commitSearchParams]);

  useEffect(() => {
    const controller = new AbortController();
    const currentSeq = ++requestSeqRef.current;

    const load = async () => {
      setIsLoading(true);
      setErrorMessage(null);
      try {
        const useSearchEndpoint =
          hasActiveFilters(committedFilters) ||
          committedFilters.sort_by !== "event_datetime" ||
          committedFilters.sort_order !== "asc";

        const result = useSearchEndpoint
          ? await searchEvents(committedFilters, controller.signal)
          : await listUpcomingEvents(
              committedFilters.page ?? 1,
              committedFilters.page_size ?? 12,
              controller.signal,
            );

        if (requestSeqRef.current !== currentSeq) {
          return;
        }
        setEvents(result.items);
        setMeta(result.meta);
      } catch (error) {
        if (controller.signal.aborted || requestSeqRef.current !== currentSeq) {
          return;
        }
        setErrorMessage(normalizeApiError(error).message);
      } finally {
        if (requestSeqRef.current === currentSeq) {
          setIsLoading(false);
        }
      }
    };

    void load();
    return () => controller.abort();
  }, [committedFilters, reloadTick]);

  const updateFilterParam = (key: string, value: string) => {
    commitSearchParams((next) => {
      if (value) {
        next.set(key, value);
      } else {
        next.delete(key);
      }
      next.set("page", "1");
    });
  };

  const clearAllFilters = () => {
    setNameInput("");
    setVenueInput("");
    const empty = new URLSearchParams();
    pendingParamsRef.current = empty;
    setSearchParams(empty);
  };

  const handleSortChange = (combined: string) => {
    const [sortBy = "event_datetime", sortOrder = "asc"] = combined.split(":");
    commitSearchParams((next) => {
      next.set("sort_by", sortBy);
      next.set("sort_order", sortOrder);
      next.set("page", "1");
    });
  };

  const handlePageChange = (nextPage: number) => {
    commitSearchParams((next) => {
      next.set("page", String(nextPage));
    });
  };

  const filtersApplied = hasActiveFilters(committedFilters);

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Explore upcoming events${user ? `, ${user.name.split(" ")[0]}` : ""}`}
        description="Search live seat availability across curated concerts, conferences, workshops, and sports."
        actions={
          <Button
            variant="outline"
            className="lg:hidden"
            onClick={() => setShowFiltersMobile((prev) => !prev)}
            leftIcon={<SlidersHorizontal className="h-4 w-4" aria-hidden="true" />}
          >
            {showFiltersMobile ? "Hide filters" : "Filters"}
          </Button>
        }
      />

      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Category shortcuts">
        {QUICK_CATEGORIES.map((item) => {
          const isSelected = (committedFilters.category ?? "") === item.value;
          return (
            <button
              key={item.label}
              type="button"
              onClick={() => updateFilterParam("category", item.value)}
              className={`rounded-full border px-3.5 py-1.5 text-sm font-medium transition-colors ${
                isSelected
                  ? "border-indigo-600 bg-indigo-600 text-white"
                  : "border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
              }`}
            >
              {item.label}
            </button>
          );
        })}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <aside
          aria-label="Event filters"
          className={`lg:col-span-3 ${showFiltersMobile ? "block" : "hidden lg:block"}`}
        >
          <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <Filter className="h-4 w-4 text-indigo-600" aria-hidden="true" />
                Filter events
              </h2>
              {filtersApplied ? (
                <button
                  type="button"
                  onClick={clearAllFilters}
                  className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                >
                  Clear all filters
                </button>
              ) : null}
            </div>

            <Input
              label="Search by event name"
              type="search"
              placeholder="e.g. Cloud Native"
              value={nameInput}
              onChange={(event) => setNameInput(event.target.value)}
            />

            <Input
              label="Search by venue"
              type="search"
              placeholder="e.g. Bengaluru"
              value={venueInput}
              onChange={(event) => setVenueInput(event.target.value)}
            />

            <Select
              label="Category"
              placeholder="All categories"
              options={CATEGORY_OPTIONS}
              value={committedFilters.category ?? ""}
              onChange={(event) => updateFilterParam("category", event.target.value)}
            />

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-1">
              <Input
                label="From date"
                type="date"
                value={committedFilters.date_from ?? ""}
                onChange={(event) => updateFilterParam("date_from", event.target.value)}
              />
              <Input
                label="To date"
                type="date"
                value={committedFilters.date_to ?? ""}
                onChange={(event) => updateFilterParam("date_to", event.target.value)}
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <Input
                label="Min price (INR)"
                type="number"
                min={0}
                placeholder="0"
                value={committedFilters.min_price ?? ""}
                onChange={(event) => updateFilterParam("min_price", event.target.value)}
              />
              <Input
                label="Max price (INR)"
                type="number"
                min={0}
                placeholder="5000"
                value={committedFilters.max_price ?? ""}
                onChange={(event) => updateFilterParam("max_price", event.target.value)}
              />
            </div>
          </div>
        </aside>

        <section className="space-y-5 lg:col-span-9" aria-label="Upcoming events list">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3">
            <p className="text-sm text-slate-600">
              {isLoading ? (
                "Loading events..."
              ) : (
                <>
                  Showing{" "}
                  <span className="font-semibold text-slate-900">{events.length}</span> of{" "}
                  <span className="font-semibold text-slate-900">{meta.total_items}</span>{" "}
                  upcoming {meta.total_items === 1 ? "event" : "events"}
                </>
              )}
            </p>

            <div className="w-48">
              <Select
                label="Sort by"
                options={SORT_OPTIONS}
                value={`${committedFilters.sort_by}:${committedFilters.sort_order}`}
                onChange={(event) => handleSortChange(event.target.value)}
              />
            </div>
          </div>

          {filtersApplied ? (
            <div className="flex flex-wrap items-center gap-2">
              {committedFilters.name ? (
                <button
                  type="button"
                  onClick={() => updateFilterParam("name", "")}
                  className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                >
                  <span>Name: {committedFilters.name}</span>
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              ) : null}
              {committedFilters.venue ? (
                <button
                  type="button"
                  onClick={() => updateFilterParam("venue", "")}
                  className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                >
                  <span>Venue: {committedFilters.venue}</span>
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              ) : null}
              {committedFilters.category ? (
                <button
                  type="button"
                  onClick={() => updateFilterParam("category", "")}
                  className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                >
                  <span>Category: {formatCategoryLabel(committedFilters.category)}</span>
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              ) : null}
            </div>
          ) : null}

          {isLoading ? (
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3">
              {Array.from({ length: 6 }).map((_, index) => (
                <div
                  key={index}
                  className="overflow-hidden rounded-xl border border-slate-200 bg-white p-4 space-y-3"
                >
                  <Skeleton className="h-40 w-full rounded-lg" />
                  <Skeleton className="h-5 w-3/4" />
                  <Skeleton className="h-4 w-1/2" />
                  <Skeleton className="h-9 w-full" />
                </div>
              ))}
            </div>
          ) : errorMessage ? (
            <ErrorState
              title="Could not load upcoming events"
              message={errorMessage}
              onRetry={() => setReloadTick((n) => n + 1)}
            />
          ) : events.length === 0 ? (
            <EmptyState
              icon={
                filtersApplied ? (
                  <Search className="h-6 w-6" aria-hidden="true" />
                ) : (
                  <Ticket className="h-6 w-6" aria-hidden="true" />
                )
              }
              title={filtersApplied ? "No matching events found" : "No upcoming events yet"}
              description={
                filtersApplied
                  ? "Try clearing one or more filters to view all upcoming events."
                  : "Upcoming events created by administrators will appear here."
              }
              action={
                filtersApplied ? (
                  <Button variant="outline" onClick={clearAllFilters}>
                    Clear all filters
                  </Button>
                ) : undefined
              }
            />
          ) : (
            <>
              <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3">
                {events.map((event) => (
                  <EventCard
                    key={event.id}
                    event={event}
                    onBook={(selected) => setSelectedEvent(selected)}
                  />
                ))}
              </div>

              <Pagination
                page={meta.page}
                totalPages={meta.total_pages}
                totalItems={meta.total_items}
                onPageChange={handlePageChange}
              />
            </>
          )}
        </section>
      </div>

      <BookEventDialog
        event={selectedEvent}
        isOpen={Boolean(selectedEvent)}
        onClose={() => setSelectedEvent(null)}
        onBooked={() => setReloadTick((n) => n + 1)}
      />
    </div>
  );
}
