import { ArrowLeft, ImagePlus, Trash2 } from "lucide-react";
import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { Alert } from "../../../components/feedback/Alert";
import { ErrorState } from "../../../components/feedback/ErrorState";
import { PageHeader } from "../../../components/feedback/PageHeader";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import { Skeleton } from "../../../components/ui/Skeleton";
import { Textarea } from "../../../components/ui/Textarea";
import { ROUTES } from "../../../routes/paths";
import { useUiStore } from "../../../stores/ui.store";
import { EVENT_CATEGORIES, type EventCategory } from "../../../types/event";
import { normalizeApiError } from "../../../utils/errors";
import {
  formatCategoryLabel,
  kolkataLocalInputToIso,
  toKolkataDateTimeLocalInput,
} from "../../../utils/formatters";
import { resolveMediaUrl } from "../../../utils/media";
import {
  createEvent,
  getEventById,
  removeEventImage,
  updateEvent,
  uploadEventImage,
} from "../../events/services/events.service";

const CATEGORY_OPTIONS = EVENT_CATEGORIES.map((category) => ({
  value: category,
  label: formatCategoryLabel(category),
}));

const ALLOWED_MIME_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;

interface AdminEventFormPageProps {
  mode: "create" | "edit";
}

export function AdminEventFormPage({ mode }: AdminEventFormPageProps) {
  const navigate = useNavigate();
  const { eventId } = useParams<{ eventId: string }>();
  const addToast = useUiStore((state) => state.addToast);

  const [isLoadingEvent, setIsLoadingEvent] = useState(mode === "edit");
  const [loadError, setLoadError] = useState<string | null>(null);

  const [eventCode, setEventCode] = useState("");
  const [name, setName] = useState("");
  const [venue, setVenue] = useState("");
  const [category, setCategory] = useState<EventCategory>("technology");
  const [eventDateTimeLocal, setEventDateTimeLocal] = useState("");
  const [ticketPrice, setTicketPrice] = useState("500");
  const [seatsAvailable, setSeatsAvailable] = useState("100");
  const [description, setDescription] = useState("");

  const [mediaId, setMediaId] = useState<string | null>(null);
  const [existingMediaUrl, setExistingMediaUrl] = useState<string | null>(null);
  const [previewObjectUrl, setPreviewObjectUrl] = useState<string | null>(null);
  const [isUploadingImage, setIsUploadingImage] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);

  const [validationError, setValidationError] = useState<string | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    return () => {
      if (previewObjectUrl) {
        URL.revokeObjectURL(previewObjectUrl);
      }
    };
  }, [previewObjectUrl]);

  useEffect(() => {
    if (mode !== "edit" || !eventId) {
      return;
    }

    let cancelled = false;
    const loadExisting = async () => {
      setIsLoadingEvent(true);
      setLoadError(null);
      try {
        const event = await getEventById(eventId);
        if (cancelled) return;
        setEventCode(event.event_code);
        setName(event.name);
        setVenue(event.venue);
        setCategory(event.category);
        setEventDateTimeLocal(toKolkataDateTimeLocalInput(event.event_datetime));
        setTicketPrice(event.ticket_price);
        setDescription(event.description ?? "");
        setMediaId(event.media_id);
        setExistingMediaUrl(resolveMediaUrl(event.image_url ?? event.thumbnail_url));
      } catch (error) {
        if (!cancelled) {
          setLoadError(normalizeApiError(error).message);
        }
      } finally {
        if (!cancelled) {
          setIsLoadingEvent(false);
        }
      }
    };

    void loadExisting();
    return () => {
      cancelled = true;
    };
  }, [mode, eventId]);

  const handleImageChange = async (changeEvent: ChangeEvent<HTMLInputElement>) => {
    const file = changeEvent.target.files?.[0];
    if (!file) return;

    if (!ALLOWED_MIME_TYPES.has(file.type)) {
      setServerError("Only JPEG, PNG, or WebP images are supported.");
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setServerError("Image file size must not exceed 5 MB.");
      return;
    }

    const nextPreview = URL.createObjectURL(file);
    if (previewObjectUrl) {
      URL.revokeObjectURL(previewObjectUrl);
    }
    setPreviewObjectUrl(nextPreview);
    setServerError(null);
    setIsUploadingImage(true);
    setUploadProgress(0);

    try {
      const uploaded = await uploadEventImage(file, (pct) => setUploadProgress(pct));
      setMediaId(uploaded.media_id);
      setExistingMediaUrl(resolveMediaUrl(uploaded.image_url));
      addToast({ kind: "success", title: "Event image uploaded" });
    } catch (error) {
      setServerError(normalizeApiError(error).message);
      URL.revokeObjectURL(nextPreview);
      setPreviewObjectUrl(null);
    } finally {
      setIsUploadingImage(false);
      setUploadProgress(null);
    }
  };

  const handleRemoveImage = async () => {
    if (mode === "edit" && eventId && mediaId) {
      try {
        await removeEventImage(eventId);
      } catch (error) {
        setServerError(normalizeApiError(error).message);
        return;
      }
    }
    if (previewObjectUrl) {
      URL.revokeObjectURL(previewObjectUrl);
      setPreviewObjectUrl(null);
    }
    setMediaId(null);
    setExistingMediaUrl(null);
  };

  const handleSubmit = async (submitEvent: FormEvent) => {
    submitEvent.preventDefault();
    if (isSubmitting || isUploadingImage) return;

    if (!eventCode.trim() || !name.trim() || !venue.trim() || !eventDateTimeLocal.trim()) {
      setValidationError("Complete all required event fields before submitting.");
      return;
    }

    const numericPrice = Number(ticketPrice);
    if (!Number.isFinite(numericPrice) || numericPrice < 0) {
      setValidationError("Ticket price must be zero or positive.");
      return;
    }

    const isoDateTime = kolkataLocalInputToIso(eventDateTimeLocal);
    if (!isoDateTime) {
      setValidationError("Provide a valid date and time.");
      return;
    }

    setValidationError(null);
    setServerError(null);
    setIsSubmitting(true);

    try {
      if (mode === "create") {
        const parsedSeats = Number(seatsAvailable);
        if (!Number.isInteger(parsedSeats) || parsedSeats < 0) {
          setValidationError("Initial seats must be a non-negative whole number.");
          setIsSubmitting(false);
          return;
        }
        await createEvent({
          event_code: eventCode.trim(),
          name: name.trim(),
          description: description.trim() || null,
          venue: venue.trim(),
          category,
          event_datetime: isoDateTime,
          ticket_price: numericPrice.toFixed(2),
          seats_available: parsedSeats,
          media_id: mediaId,
        });
        addToast({ kind: "success", title: "Event created successfully" });
      } else if (eventId) {
        await updateEvent(eventId, {
          event_code: eventCode.trim(),
          name: name.trim(),
          description: description.trim() || null,
          venue: venue.trim(),
          category,
          event_datetime: isoDateTime,
          ticket_price: numericPrice.toFixed(2),
          media_id: mediaId,
        });
        addToast({ kind: "success", title: "Event updated successfully" });
      }
      navigate(ROUTES.adminEvents, { replace: true });
    } catch (error) {
      setServerError(normalizeApiError(error).message);
    } finally {
      setIsSubmitting(false);
    }
  };

  if (isLoadingEvent) {
    return <Skeleton className="h-96 w-full rounded-2xl" />;
  }

  if (loadError) {
    return (
      <div className="space-y-4">
        <Link
          to={ROUTES.adminEvents}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 hover:text-indigo-700"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to Manage Events
        </Link>
        <ErrorState title="Could not load event" message={loadError} />
      </div>
    );
  }

  const displayedPreview = previewObjectUrl ?? existingMediaUrl;

  return (
    <div className="space-y-6">
      <Link
        to={ROUTES.adminEvents}
        className="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 hover:text-indigo-700"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Back to Manage Events
      </Link>

      <PageHeader
        title={mode === "create" ? "Create Event" : "Edit Event"}
        description={
          mode === "create"
            ? "Publish a new upcoming event with initial seat capacity."
            : "Update event metadata and pricing. Use Add Seats on Manage Events to increase seat capacity."
        }
      />

      <Card className="p-6">
        <form noValidate onSubmit={handleSubmit} className="space-y-5">
          {validationError ? <Alert tone="warning">{validationError}</Alert> : null}
          {serverError ? <Alert tone="error">{serverError}</Alert> : null}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Input
              label="Event code"
              required
              placeholder="e.g. TECH-2027"
              helperText="Letters, numbers, hyphens, and underscores only."
              value={eventCode}
              onChange={(e) => setEventCode(e.target.value)}
            />
            <Select
              label="Category"
              required
              options={CATEGORY_OPTIONS}
              value={category}
              onChange={(e) => setCategory(e.target.value as EventCategory)}
            />
          </div>

          <Input
            label="Event name"
            required
            placeholder="e.g. Cloud Native Summit India"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />

          <Input
            label="Venue"
            required
            placeholder="e.g. Bengaluru International Exhibition Centre"
            value={venue}
            onChange={(e) => setVenue(e.target.value)}
          />

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <Input
              label="Date & time (IST)"
              type="datetime-local"
              required
              value={eventDateTimeLocal}
              onChange={(e) => setEventDateTimeLocal(e.target.value)}
            />
            <Input
              label="Ticket price (INR)"
              type="number"
              min={0}
              step="0.01"
              required
              value={ticketPrice}
              onChange={(e) => setTicketPrice(e.target.value)}
            />
            {mode === "create" ? (
              <Input
                label="Initial seats"
                type="number"
                min={0}
                step={1}
                required
                value={seatsAvailable}
                onChange={(e) => setSeatsAvailable(e.target.value)}
              />
            ) : null}
          </div>

          <Textarea
            label="Description"
            placeholder="Describe speakers, agenda, or entry instructions..."
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />

          <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="text-sm font-medium text-slate-800">Event cover image</p>
                <p className="text-xs text-slate-500">
                  Optional JPEG, PNG, or WebP image (max 5 MB).
                </p>
              </div>
              <div className="flex items-center gap-2">
                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-50">
                  <ImagePlus className="h-4 w-4" aria-hidden="true" />
                  <span>
                    {isUploadingImage
                      ? uploadProgress !== null && uploadProgress < 100
                        ? `Uploading ${uploadProgress}%...`
                        : "Processing image..."
                      : "Upload image"}
                  </span>
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    disabled={isUploadingImage}
                    onChange={(e) => void handleImageChange(e)}
                    className="sr-only"
                  />
                </label>
                {displayedPreview ? (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => void handleRemoveImage()}
                    leftIcon={<Trash2 className="h-4 w-4" aria-hidden="true" />}
                  >
                    Remove
                  </Button>
                ) : null}
              </div>
            </div>

            {displayedPreview ? (
              <img
                src={displayedPreview}
                alt="Event cover preview"
                className="mt-3 aspect-[16/9] max-h-56 rounded-lg border border-slate-200 object-cover"
              />
            ) : null}
          </div>

          <div className="flex justify-end gap-3 border-t border-slate-200 pt-4">
            <Link
              to={ROUTES.adminEvents}
              className="inline-flex items-center rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
            >
              Cancel
            </Link>
            <Button
              type="submit"
              isLoading={isSubmitting}
              loadingText={mode === "create" ? "Creating..." : "Saving..."}
              disabled={isUploadingImage}
            >
              {mode === "create" ? "Create event" : "Save changes"}
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
