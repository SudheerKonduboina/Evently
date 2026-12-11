import { ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";

import { ROUTES } from "../routes/paths";
import { useAuthStore } from "../stores/auth.store";

export function ForbiddenPage() {
  const user = useAuthStore((state) => state.user);
  const target = user?.role === "admin" ? ROUTES.admin : ROUTES.events;

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-xs">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-red-50 text-red-700">
          <ShieldAlert className="h-6 w-6" aria-hidden="true" />
        </div>
        <p className="text-xs font-semibold uppercase tracking-wider text-red-700">
          403 Forbidden
        </p>
        <h1 className="mt-2 text-2xl font-bold text-slate-900">Access denied</h1>
        <p className="mt-2 text-sm text-slate-600">
          You do not have administrator permission to access this area.
        </p>
        <div className="mt-6">
          <Link
            to={target}
            className="inline-flex items-center justify-center rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Return to your dashboard
          </Link>
        </div>
      </div>
    </main>
  );
}
