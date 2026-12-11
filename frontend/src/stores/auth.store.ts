import axios from "axios";
import { create } from "zustand";

import { envConfig } from "../config/env";
import type { ApiSuccessResponse } from "../types/api";
import type { AuthTokenPayload, SessionStatus, UserPublic } from "../types/auth";
import { normalizeApiError } from "../utils/errors";
import { useUiStore } from "./ui.store";

const authHttp = axios.create({
  baseURL: envConfig.apiBaseUrl,
  timeout: 10_000,
  withCredentials: true,
  headers: {
    Accept: "application/json",
  },
});

interface AuthState {
  status: SessionStatus;
  user: UserPublic | null;
  accessToken: string | null;
  recoveryError: string | null;
  sessionEpoch: number;
  initializeSession: () => Promise<void>;
  refreshAccessToken: () => Promise<string | null>;
  setSession: (payload: AuthTokenPayload) => void;
  logout: () => Promise<void>;
  resetAuth: () => void;
}

let inFlightRefresh: Promise<string | null> | null = null;

export const useAuthStore = create<AuthState>((set, get) => ({
  status: "initializing",
  user: null,
  accessToken: null,
  recoveryError: null,
  sessionEpoch: 0,

  setSession: (payload) => {
    set((state) => ({
      status: "authenticated",
      user: payload.user,
      accessToken: payload.access_token,
      recoveryError: null,
      sessionEpoch: state.sessionEpoch + 1,
    }));
  },

  resetAuth: () => {
    inFlightRefresh = null;
    useUiStore.getState().clearToasts();
    set((state) => ({
      status: "unauthenticated",
      user: null,
      accessToken: null,
      recoveryError: null,
      sessionEpoch: state.sessionEpoch + 1,
    }));
  },

  refreshAccessToken: async () => {
    if (inFlightRefresh) {
      return inFlightRefresh;
    }

    const epochAtStart = get().sessionEpoch;
    inFlightRefresh = (async () => {
      try {
        const response = await authHttp.post<ApiSuccessResponse<AuthTokenPayload>>(
          "/auth/refresh",
        );
        if (get().sessionEpoch !== epochAtStart) {
          return null;
        }
        const payload = response.data.data;
        set({
          status: "authenticated",
          user: payload.user,
          accessToken: payload.access_token,
          recoveryError: null,
        });
        return payload.access_token;
      } catch (error) {
        if (get().sessionEpoch !== epochAtStart) {
          return null;
        }
        const apiError = normalizeApiError(error);
        if (apiError.status === 401 || apiError.status === 403) {
          set({
            status: "unauthenticated",
            user: null,
            accessToken: null,
            recoveryError: null,
          });
          return null;
        }
        set({
          status: "recovery-error",
          user: null,
          accessToken: null,
          recoveryError: apiError.message,
        });
        return null;
      } finally {
        inFlightRefresh = null;
      }
    })();

    return inFlightRefresh;
  },

  initializeSession: async () => {
    const currentStatus = get().status;
    if (currentStatus === "authenticated" && get().accessToken) {
      return;
    }
    if (currentStatus !== "initializing") {
      set({ status: "initializing", recoveryError: null });
    }
    await get().refreshAccessToken();
  },

  logout: async () => {
    const token = get().accessToken;
    inFlightRefresh = null;
    useUiStore.getState().clearToasts();
    set((state) => ({
      status: "unauthenticated",
      user: null,
      accessToken: null,
      recoveryError: null,
      sessionEpoch: state.sessionEpoch + 1,
    }));

    try {
      await authHttp.post(
        "/auth/logout",
        undefined,
        token ? { headers: { Authorization: `Bearer ${token}` } } : undefined,
      );
    } catch {
      // Local credentials are already cleared; ignore transport errors during logout.
    }
  },
}));
