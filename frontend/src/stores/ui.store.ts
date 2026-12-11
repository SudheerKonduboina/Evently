import { create } from "zustand";

export type NotificationKind = "success" | "error" | "warning" | "info";

export interface ToastItem {
  id: string;
  kind: NotificationKind;
  title: string;
  description?: string;
}

interface UiState {
  toasts: ToastItem[];
  mobileNavOpen: boolean;
  addToast: (toast: Omit<ToastItem, "id">) => string;
  dismissToast: (id: string) => void;
  clearToasts: () => void;
  setMobileNavOpen: (open: boolean) => void;
}

export const useUiStore = create<UiState>((set) => ({
  toasts: [],
  mobileNavOpen: false,

  addToast: (toast) => {
    const id =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID()
        : `toast-${Date.now()}-${Math.random().toString(16).slice(2)}`;
    set((state) => ({
      toasts: [...state.toasts.slice(-3), { ...toast, id }],
    }));
    return id;
  },

  dismissToast: (id) =>
    set((state) => ({
      toasts: state.toasts.filter((item) => item.id !== id),
    })),

  clearToasts: () => set({ toasts: [] }),

  setMobileNavOpen: (open) => set({ mobileNavOpen: open }),
}));
