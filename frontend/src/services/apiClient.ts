import axios, { type InternalAxiosRequestConfig } from "axios";

import { envConfig } from "../config/env";
import { useAuthStore } from "../stores/auth.store";
import { normalizeApiErrorAsync } from "../utils/errors";

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retriedAfterRefresh?: boolean;
}

const AUTH_EXEMPT_PATHS = new Set([
  "/auth/login",
  "/auth/register",
  "/auth/refresh",
  "/auth/logout",
]);

function isApprovedBackendUrl(url: string | undefined): boolean {
  if (!url || (!/^[a-zA-Z][a-zA-Z\d+\-.]*:/.test(url) && !url.startsWith("//"))) {
    return true;
  }
  try {
    return new URL(url, envConfig.apiOrigin).origin === envConfig.apiOrigin;
  } catch {
    return false;
  }
}

export const apiClient = axios.create({
  baseURL: envConfig.apiBaseUrl,
  timeout: 10_000,
  withCredentials: true,
  headers: {
    Accept: "application/json",
  },
});

apiClient.interceptors.request.use((config) => {
  if (!isApprovedBackendUrl(config.url)) {
    return config;
  }
  const token = useAuthStore.getState().accessToken;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (!axios.isAxiosError(error)) {
      return Promise.reject(await normalizeApiErrorAsync(error));
    }

    const config = error.config as RetryableRequestConfig | undefined;
    const status = error.response?.status;
    const requestUrl = config?.url ?? "";
    const isAuthExempt = AUTH_EXEMPT_PATHS.has(requestUrl);

    if (
      status === 401 &&
      config &&
      !config._retriedAfterRefresh &&
      !isAuthExempt &&
      isApprovedBackendUrl(requestUrl)
    ) {
      config._retriedAfterRefresh = true;
      const refreshedToken = await useAuthStore.getState().refreshAccessToken();
      if (refreshedToken) {
        config.headers.Authorization = `Bearer ${refreshedToken}`;
        return apiClient.request(config);
      }
    }

    return Promise.reject(await normalizeApiErrorAsync(error));
  },
);
