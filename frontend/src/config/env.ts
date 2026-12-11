export interface FrontendEnvConfig {
  apiBaseUrl: string;
  apiOrigin: string;
  appName: string;
}

export function parseEnvConfig(rawEnv: {
  VITE_API_BASE_URL?: string;
  VITE_APP_NAME?: string;
}): FrontendEnvConfig {
  const rawUrl = rawEnv.VITE_API_BASE_URL?.trim();
  const baseUrl = rawUrl || "http://localhost:8000/api";

  let parsed: URL;
  try {
    parsed = new URL(baseUrl);
  } catch {
    throw new Error("VITE_API_BASE_URL must be a valid http or https URL.");
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new Error("Unsupported API URL protocol in VITE_API_BASE_URL.");
  }

  const normalizedBaseUrl = baseUrl.replace(/\/+$/, "");
  if (!normalizedBaseUrl.endsWith("/api")) {
    throw new Error("VITE_API_BASE_URL must end with the /api prefix.");
  }

  const appName = rawEnv.VITE_APP_NAME?.trim() || "Evently";

  return {
    apiBaseUrl: normalizedBaseUrl,
    apiOrigin: parsed.origin,
    appName,
  };
}

export const envConfig = parseEnvConfig(import.meta.env);
