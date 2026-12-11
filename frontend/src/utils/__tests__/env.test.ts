import { describe, expect, it } from "vitest";

import { parseEnvConfig } from "../../config/env";

describe("parseEnvConfig", () => {
  it("uses defaults when environment variables are omitted", () => {
    const config = parseEnvConfig({});
    expect(config).toEqual({
      apiBaseUrl: "http://localhost:8000/api",
      apiOrigin: "http://localhost:8000",
      appName: "Evently",
    });
  });

  it("normalizes trailing slashes from VITE_API_BASE_URL", () => {
    const config = parseEnvConfig({
      VITE_API_BASE_URL: "https://api.example.com/api/",
      VITE_APP_NAME: "EventPass",
    });
    expect(config.apiBaseUrl).toBe("https://api.example.com/api");
    expect(config.apiOrigin).toBe("https://api.example.com");
    expect(config.appName).toBe("EventPass");
  });

  it("throws when VITE_API_BASE_URL is not a valid URL", () => {
    expect(() => parseEnvConfig({ VITE_API_BASE_URL: "not-a-url" })).toThrow(
      "VITE_API_BASE_URL must be a valid http or https URL.",
    );
  });

  it("throws when VITE_API_BASE_URL uses an unsupported protocol", () => {
    expect(() => parseEnvConfig({ VITE_API_BASE_URL: "ftp://localhost:8000/api" })).toThrow(
      "Unsupported API URL protocol in VITE_API_BASE_URL.",
    );
  });

  it("throws when VITE_API_BASE_URL is missing the /api prefix", () => {
    expect(() => parseEnvConfig({ VITE_API_BASE_URL: "http://localhost:8000" })).toThrow(
      "VITE_API_BASE_URL must end with the /api prefix.",
    );
  });
});
