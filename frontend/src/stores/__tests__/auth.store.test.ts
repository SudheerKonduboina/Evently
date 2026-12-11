import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import { useAuthStore } from "../auth.store";
import { mockUserAdmin, mockUserCustomer, TEST_API_BASE } from "../../test/mocks/handlers";
import { server } from "../../test/mocks/server";

describe("useAuthStore", () => {
  beforeEach(() => {
    useAuthStore.getState().resetAuth();
  });

  it("initializes as unauthenticated when refresh cookie is absent", async () => {
    await useAuthStore.getState().initializeSession();
    const state = useAuthStore.getState();
    expect(state.status).toBe("unauthenticated");
    expect(state.accessToken).toBeNull();
    expect(state.user).toBeNull();
  });

  it("restores authenticated session cleanly on valid refresh response", async () => {
    server.use(
      http.post(`${TEST_API_BASE}/auth/refresh`, () => {
        return HttpResponse.json({
          success: true,
          message: "Session refreshed.",
          data: {
            access_token: "refreshed-jwt-token",
            token_type: "bearer",
            expires_in: 900,
            user: mockUserCustomer,
          },
          meta: null,
        });
      }),
    );

    await Promise.all([
      useAuthStore.getState().initializeSession(),
      useAuthStore.getState().initializeSession(),
    ]);

    const state = useAuthStore.getState();
    expect(state.status).toBe("authenticated");
    expect(state.accessToken).toBe("refreshed-jwt-token");
    expect(state.user).toEqual(mockUserCustomer);
  });

  it("transitions to recovery-error when refresh fails with network/503 failure", async () => {
    server.use(
      http.post(`${TEST_API_BASE}/auth/refresh`, () => {
        return HttpResponse.json(
          {
            success: false,
            error: { code: "SERVICE_UNAVAILABLE", message: "DB unavailable", details: [] },
          },
          { status: 503 },
        );
      }),
    );

    await useAuthStore.getState().initializeSession();
    expect(useAuthStore.getState().status).toBe("recovery-error");
    expect(useAuthStore.getState().recoveryError).toContain("DB unavailable");
  });

  it("prevents obsolete refresh responses from restoring session after logout", async () => {
    let resolveRefresh!: () => void;
    const delayed = new Promise<void>((resolve) => {
      resolveRefresh = resolve;
    });

    server.use(
      http.post(`${TEST_API_BASE}/auth/refresh`, async () => {
        await delayed;
        return HttpResponse.json({
          success: true,
          message: null,
          data: {
            access_token: "stale-token",
            token_type: "bearer",
            expires_in: 900,
            user: mockUserAdmin,
          },
          meta: null,
        });
      }),
    );

    const initPromise = useAuthStore.getState().initializeSession();
    await useAuthStore.getState().logout();
    resolveRefresh();
    await initPromise;

    const state = useAuthStore.getState();
    expect(state.status).toBe("unauthenticated");
    expect(state.accessToken).toBeNull();
    expect(state.user).toBeNull();
  });

  it("stores credentials in memory only and clears state on logout", async () => {
    useAuthStore.getState().setSession({
      access_token: "mem-token",
      token_type: "bearer",
      expires_in: 900,
      user: mockUserCustomer,
    });

    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
    expect(useAuthStore.getState().accessToken).toBe("mem-token");

    await useAuthStore.getState().logout();
    expect(useAuthStore.getState().status).toBe("unauthenticated");
    expect(useAuthStore.getState().accessToken).toBeNull();
    expect(useAuthStore.getState().user).toBeNull();
  });

  it("ignores delayed refresh errors after logout and clears recoveryError via reset", async () => {
    let resolveFail!: () => void;
    const delayed = new Promise<void>((resolve) => {
      resolveFail = resolve;
    });

    server.use(
      http.post(`${TEST_API_BASE}/auth/refresh`, async () => {
        await delayed;
        return HttpResponse.error();
      }),
    );

    const refreshPromise = useAuthStore.getState().initializeSession();
    useAuthStore.getState().resetAuth();
    resolveFail();
    await refreshPromise;

    expect(useAuthStore.getState().status).toBe("unauthenticated");
    expect(useAuthStore.getState().recoveryError).toBeNull();
  });
});
