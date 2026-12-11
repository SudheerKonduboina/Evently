const DEFAULT_CURRENCY = "INR";
const DEFAULT_LOCALE = "en-IN";
const DEFAULT_TIMEZONE = "Asia/Kolkata";

const currencyFormatterCache = new Map<string, Intl.NumberFormat>();

function getCurrencyFormatter(currency: string): Intl.NumberFormat {
  const key = currency || DEFAULT_CURRENCY;
  const existing = currencyFormatterCache.get(key);
  if (existing) {
    return existing;
  }
  const formatter = new Intl.NumberFormat(DEFAULT_LOCALE, {
    style: "currency",
    currency: key,
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  currencyFormatterCache.set(key, formatter);
  return formatter;
}

export function formatCurrency(
  amount: string | number,
  currency = DEFAULT_CURRENCY,
): string {
  const numericValue = typeof amount === "number" ? amount : Number(amount);
  if (!Number.isFinite(numericValue)) {
    return `${currency} 0.00`;
  }
  return getCurrencyFormatter(currency).format(numericValue);
}

export function formatEventDateTime(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return "Invalid date";
  }
  return new Intl.DateTimeFormat(DEFAULT_LOCALE, {
    timeZone: DEFAULT_TIMEZONE,
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function formatEventDate(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return "Invalid date";
  }
  return new Intl.DateTimeFormat(DEFAULT_LOCALE, {
    timeZone: DEFAULT_TIMEZONE,
    weekday: "short",
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(date);
}

export function toKolkataDateTimeLocalInput(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: DEFAULT_TIMEZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(date);

  const map = new Map(parts.map((part) => [part.type, part.value]));
  const hour = map.get("hour") === "24" ? "00" : (map.get("hour") ?? "00");
  return `${map.get("year")}-${map.get("month")}-${map.get("day")}T${hour}:${map.get("minute")}`;
}

export function kolkataLocalInputToIso(localDateTime: string): string {
  const trimmed = localDateTime.trim();
  if (!trimmed) {
    return "";
  }
  const normalized = trimmed.length === 16 ? `${trimmed}:00` : trimmed;
  return `${normalized}+05:30`;
}

export function formatCategoryLabel(category: string): string {
  if (!category) {
    return "Other";
  }
  return category.charAt(0).toUpperCase() + category.slice(1).toLowerCase();
}
