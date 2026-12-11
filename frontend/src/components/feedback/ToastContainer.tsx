import { CheckCircle2, AlertCircle, Info, AlertTriangle, X } from "lucide-react";

import { useUiStore, type NotificationKind } from "../../stores/ui.store";

const ICON_MAP: Record<NotificationKind, typeof Info> = {
  success: CheckCircle2,
  error: AlertCircle,
  warning: AlertTriangle,
  info: Info,
};

const STYLE_MAP: Record<NotificationKind, string> = {
  success: "border-green-200 bg-white text-green-900",
  error: "border-red-200 bg-white text-red-900",
  warning: "border-amber-200 bg-white text-amber-900",
  info: "border-indigo-200 bg-white text-slate-900",
};

export function ToastContainer() {
  const toasts = useUiStore((state) => state.toasts);
  const dismissToast = useUiStore((state) => state.dismissToast);

  if (toasts.length === 0) {
    return null;
  }

  return (
    <div
      aria-live="polite"
      aria-label="Notifications"
      className="pointer-events-none fixed right-4 bottom-4 left-4 z-50 flex flex-col gap-2.5 sm:right-auto sm:w-full sm:max-w-sm"
    >
      {toasts.map((toast) => {
        const Icon = ICON_MAP[toast.kind];
        return (
          <div
            key={toast.id}
            role={toast.kind === "error" ? "alert" : "status"}
            className={`pointer-events-auto flex items-start gap-3 rounded-xl border p-4 shadow-lg ${STYLE_MAP[toast.kind]}`}
          >
            <Icon className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div className="min-w-0 flex-1 text-sm">
              <p className="font-semibold">{toast.title}</p>
              {toast.description ? (
                <p className="mt-0.5 text-xs text-slate-600">{toast.description}</p>
              ) : null}
            </div>
            <button
              type="button"
              onClick={() => dismissToast(toast.id)}
              aria-label="Dismiss notification"
              className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
