import { describe, expect, it } from "vitest";

import {
  formatCategoryLabel,
  formatCurrency,
  formatEventDate,
  formatEventDateTime,
  kolkataLocalInputToIso,
  toKolkataDateTimeLocalInput,
} from "../../utils/formatters";
import { resolveMediaUrl } from "../../utils/media";

describe("formatters", () => {
  it("formats INR currency consistently", () => {
    expect(formatCurrency("1500.00")).toContain("1,500.00");
    expect(formatCurrency(250)).toContain("250.00");
    expect(formatCurrency(0)).toContain("0.00");
    expect(formatCurrency("invalid")).toBe("INR 0.00");
  });

  it("formats event timestamps in Asia/Kolkata timezone", () => {
    const formatted = formatEventDateTime("2027-03-15T12:30:00Z");
    expect(formatted).toContain("Mar");
    expect(formatted).toContain("2027");
    expect(formatted.toLowerCase()).toContain("6:00 pm");
    expect(formatEventDate("2027-03-15T12:30:00Z")).toContain("2027");
  });

  it("handles invalid dates gracefully", () => {
    expect(formatEventDateTime("not-a-date")).toBe("Invalid date");
    expect(formatEventDate("not-a-date")).toBe("Invalid date");
    expect(toKolkataDateTimeLocalInput("not-a-date")).toBe("");
  });

  it("converts between ISO timestamps and Asia/Kolkata datetime-local inputs", () => {
    const localInput = toKolkataDateTimeLocalInput("2027-03-15T12:30:00Z");
    expect(localInput).toBe("2027-03-15T18:00");
    expect(kolkataLocalInputToIso("2027-03-15T18:00")).toBe("2027-03-15T18:00:00+05:30");
    expect(kolkataLocalInputToIso("")).toBe("");
  });

  it("formats category labels cleanly", () => {
    expect(formatCategoryLabel("technology")).toBe("Technology");
    expect(formatCategoryLabel("")).toBe("Other");
  });
});

describe("resolveMediaUrl", () => {
  it("resolves backend relative media paths to API origin", () => {
    expect(resolveMediaUrl("/api/media/events/123/cover")).toBe(
      "http://localhost:8000/api/media/events/123/cover",
    );
    expect(resolveMediaUrl("api/media/events/123/thumbnail")).toBe(
      "http://localhost:8000/api/media/events/123/thumbnail",
    );
    expect(resolveMediaUrl("https://cdn.example.com/a.webp")).toBe(
      "https://cdn.example.com/a.webp",
    );
    expect(resolveMediaUrl(null)).toBeNull();
  });
});
