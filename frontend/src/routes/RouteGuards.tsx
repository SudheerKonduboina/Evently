import { Ticket } from "lucide-react";
import { useEffect, type ReactNode } from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";

import { ErrorState } from "../components/feedback/ErrorState";
import { Spinner } from "../components/ui/Spinner";
import { envConfig } from "../config/env";
import { useAuthStore } from "../stores/auth.store";
import { ROUTES } from "./paths";

function SessionLoadingScreen() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 px-4 text-center">
      <div className="flex items-center gap-2.5 text-lg font-bold text-slate-900">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white">
          <Ticket className="h-5 w-5" aria-hidden="true" />
        </span>
        <span>{envConfig.appName}</span>
      </div>
      <div className="mt-6 flex items-center gap-3 text-sm text-slate-600">
        <Spinner size="sm" label="Restoring session" />
        <span>Verifying session...</span>
      </div>
    </div>
  );
}

export function SessionInitializer({ children }: { children: ReactNode }) {
  const status = useAuthStore((state) => state.status);
  const recoveryError = useAuthStore((state) => state.recoveryError);
  const initializeSession = useAuthStore((state) => state.initializeSession);

  useEffect(() => {
    void initializeSession();
  }, [initializeSession]);

  if (status === "initializing") {
    return <SessionLoadingScreen />;
  }

  if (status === "recovery-error") {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
        <div className="w-full max-w-md">
          <ErrorState
            title="Unable to verify session"
            message={
              recoveryError ??
              "The authentication service is temporarily unavailable."
            }
            onRetry={() => void initializeSession()}
          />
        </div>
      </main>
    );
  }

  return <>{children}</>;
}

export function RootRedirect() {
  const status = useAuthStore((state) => state.status);
  const user = useAuthStore((state) => state.user);

  if (status === "initializing") {
    return <SessionLoadingScreen />;
  }

  if (status === "authenticated" && user) {
    return (
      <Navigate
        to={user.role === "admin" ? ROUTES.admin : ROUTES.events}
        replace
      />
    );
  }

  return <Navigate to={ROUTES.login} replace />;
}

export function GuestRoute() {
  const status = useAuthStore((state) => state.status);
  const user = useAuthStore((state) => state.user);

  if (status === "initializing") {
    return <SessionLoadingScreen />;
  }

  if (status === "authenticated" && user) {
    return (
      <Navigate
        to={user.role === "admin" ? ROUTES.admin : ROUTES.events}
        replace
      />
    );
  }

  return <Outlet />;
}

export function ProtectedRoute() {
  const status = useAuthStore((state) => state.status);
  const user = useAuthStore((state) => state.user);
  const location = useLocation();

  if (status === "initializing") {
    return <SessionLoadingScreen />;
  }

  if (status !== "authenticated" || !user) {
    const returnTo = `${location.pathname}${location.search}`;
    return (
      <Navigate
        to={`${ROUTES.login}?returnTo=${encodeURIComponent(returnTo)}`}
        replace
      />
    );
  }

  return <Outlet />;
}

export function AdminRoute() {
  const status = useAuthStore((state) => state.status);
  const user = useAuthStore((state) => state.user);
  const location = useLocation();

  if (status === "initializing") {
    return <SessionLoadingScreen />;
  }

  if (status !== "authenticated" || !user) {
    const returnTo = `${location.pathname}${location.search}`;
    return (
      <Navigate
        to={`${ROUTES.login}?returnTo=${encodeURIComponent(returnTo)}`}
        replace
      />
    );
  }

  if (user.role !== "admin") {
    return <Navigate to={ROUTES.forbidden} replace />;
  }

  return <Outlet />;
}
