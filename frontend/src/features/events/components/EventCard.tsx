import { Calendar, MapPin, Ticket } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { Badge, type BadgeTone } from "../../../components/ui/Badge";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { ROUTES } from "../../../routes/paths";
import type { EventItem } from "../../../types/event";
import {
  formatCategoryLabel,
  formatCurrency,
  formatEventDateTime,
} from "../../../utils/formatters";
import { resolveMediaUrl } from "../../../utils/media";

interface EventCardProps {
  event: EventItem;
  onBook: (event: EventItem) => void;
}

function getAvailabilityBadge(event: EventItem): { label: string; tone: BadgeTone } {
  if (event.status === "started") {
    return { label: "Event started", tone: "neutral" };
  }
  if (event.seats_available <= 0 || event.status === "sold_out") {
    return { label: "Sold out", tone: "danger" };
  }
  if (event.seats_available <= 10) {
    return { label: `${event.seats_available} seats left`, tone: "warning" };
  }
  return { label: `${event.seats_available} seats left`, tone: "success" };
}

export function EventCard({ event, onBook }: EventCardProps) {
  const [imageError, setImageError] = useState(false);
  const mediaSrc = resolveMediaUrl(event.thumbnail_url ?? event.image_url);
  const availability = getAvailabilityBadge(event);

  return (
    <Card className="flex flex-col overflow-hidden transition-shadow hover:shadow-md">
      <div className="relative aspect-[16/9] w-full overflow-hidden bg-slate-100">
        {mediaSrc && !imageError ? (
          <img
            src={mediaSrc}
            alt={event.name}
            loading="lazy"
            onError={() => setImageError(true)}
            className="h-full w-full object-cover"
          />
        ) : (
          <div className="flex h-full w-full flex-col items-center justify-center bg-gradient-to-br from-indigo-50 to-slate-100 text-indigo-600">
            <Ticket className="h-9 w-9" aria-hidden="true" />
          </div>
        )}
        <div className="absolute top-3 left-3 flex flex-wrap gap-1.5">
          <Badge tone="primary">{formatCategoryLabel(event.category)}</Badge>
        </div>
        <div className="absolute top-3 right-3">
          <Badge tone={availability.tone}>{availability.label}</Badge>
        </div>
      </div>

      <div className="flex flex-1 flex-col p-5">
        <div className="mb-1.5 flex items-center justify-between gap-2">
          <span className="font-mono text-xs font-medium text-slate-500">
            {event.event_code}
          </span>
          <span className="text-base font-bold text-slate-900">
            {formatCurrency(event.ticket_price)}
          </span>
        </div>

        <h3 className="line-clamp-2 text-lg font-semibold text-slate-900">
          <Link
            to={ROUTES.eventDetails(event.id)}
            className="hover:text-indigo-600 focus-visible:outline-none"
          >
            {event.name}
          </Link>
        </h3>

        <dl className="mt-3 space-y-1.5 text-sm text-slate-600">
          <div className="flex items-start gap-2">
            <Calendar className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
            <dd>{formatEventDateTime(event.event_datetime)}</dd>
          </div>
          <div className="flex items-start gap-2">
            <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
            <dd className="line-clamp-1">{event.venue}</dd>
          </div>
        </dl>

        <div className="mt-5 flex items-center gap-2.5 border-t border-slate-100 pt-4">
          <Link
            to={ROUTES.eventDetails(event.id)}
            className="inline-flex flex-1 items-center justify-center rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 transition-colors hover:bg-slate-50"
          >
            Details
          </Link>
          <Button
            className="flex-1"
            disabled={!event.is_bookable}
            onClick={() => onBook(event)}
          >
            {event.is_bookable ? "Book tickets" : availability.label}
          </Button>
        </div>
      </div>
    </Card>
  );
}
