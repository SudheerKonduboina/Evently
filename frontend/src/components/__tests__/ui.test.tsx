import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Alert } from "../feedback/Alert";
import { AppErrorBoundary } from "../feedback/AppErrorBoundary";
import { EmptyState } from "../feedback/EmptyState";
import { ErrorState } from "../feedback/ErrorState";
import { OfflineBanner } from "../feedback/OfflineBanner";
import { Pagination } from "../feedback/Pagination";
import { ToastContainer } from "../feedback/ToastContainer";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { Dialog } from "../ui/Dialog";
import { Input } from "../ui/Input";
import { Select } from "../ui/Select";
import { Textarea } from "../ui/Textarea";
import { useUiStore } from "../../stores/ui.store";

describe("shared UI and feedback components", () => {
  it("renders accessible Input, Select, Textarea errors and Button loading states", () => {
    render(
      <div>
        <Input label="Event Name" error="Name is required" required />
        <Input label="Venue Hint" helperText="Include city" />
        <Select
          label="Category"
          placeholder="Select..."
          required
          error="Category is required"
          options={[{ value: "music", label: "Music" }]}
        />
        <Textarea label="Notes" error="Too long" />
        <Textarea label="Optional Notes" helperText="Markdown not needed" />
        <Button isLoading loadingText="Saving...">
          Save
        </Button>
        <Badge tone="success">Confirmed</Badge>
      </div>,
    );

    const input = screen.getByLabelText(/Event Name/i);
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Include city")).toBeInTheDocument();
    expect(screen.getByLabelText(/Category/i)).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText(/^Notes/i)).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Markdown not needed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Saving/i })).toBeDisabled();
    expect(screen.getByText("Confirmed")).toBeInTheDocument();
  });

  it("closes Dialog on Escape key or close button", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();

    render(
      <Dialog isOpen title="Confirm Action" description="Review before continuing" onClose={onClose}>
        <p>Dialog content</p>
      </Dialog>,
    );

    expect(screen.getByRole("dialog", { name: "Confirm Action" })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Close dialog" }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it("handles Pagination, Alert, EmptyState, ErrorState, and ToastContainer", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    const onRetry = vi.fn();

    useUiStore.getState().clearToasts();
    useUiStore.getState().setMobileNavOpen(true);
    expect(useUiStore.getState().mobileNavOpen).toBe(true);
    useUiStore.getState().setMobileNavOpen(false);
    useUiStore.getState().addToast({ kind: "success", title: "Saved", description: "Done" });

    render(
      <div>
        <Alert tone="warning" title="Heads up">
          Low seats remaining
        </Alert>
        <EmptyState title="No events" description="Check back soon." />
        <ErrorState message="Server down" onRetry={onRetry} />
        <Pagination page={2} totalPages={3} totalItems={30} onPageChange={onPageChange} />
        <ToastContainer />
      </div>,
    );

    await user.click(screen.getByRole("button", { name: /Previous/i }));
    await user.click(screen.getByRole("button", { name: /Next/i }));
    await user.click(screen.getByRole("button", { name: /Try again/i }));
    await user.click(screen.getByRole("button", { name: /Dismiss notification/i }));

    expect(onPageChange).toHaveBeenNthCalledWith(1, 1);
    expect(onPageChange).toHaveBeenNthCalledWith(2, 3);
    expect(onRetry).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Saved")).not.toBeInTheDocument();
  });

  it("renders AppErrorBoundary fallback without exposing stack traces", () => {
    const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    function BrokenChild(): never {
      throw new Error("Sensitive internal details");
    }

    render(
      <AppErrorBoundary>
        <BrokenChild />
      </AppErrorBoundary>,
    );

    expect(screen.getByText("Something went wrong")).toBeInTheDocument();
    expect(screen.queryByText(/Sensitive internal details/i)).not.toBeInTheDocument();
    consoleSpy.mockRestore();
  });

  it("toggles OfflineBanner visibility across offline and online window events", () => {
    render(<OfflineBanner />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    act(() => {
      window.dispatchEvent(new Event("offline"));
    });
    expect(screen.getByRole("status")).toHaveTextContent(/Connection unavailable/i);

    act(() => {
      window.dispatchEvent(new Event("online"));
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("handles Pagination boundary states and closed Dialog invisibility", () => {
    const onPageChange = vi.fn();
    render(
      <div>
        <Dialog isOpen={false} title="Hidden" onClose={vi.fn()}>
          <p>Should not render</p>
        </Dialog>
        <Pagination page={1} totalPages={2} totalItems={24} onPageChange={onPageChange} />
        <Pagination page={1} totalPages={1} totalItems={5} onPageChange={onPageChange} />
      </div>,
    );

    expect(screen.queryByText("Should not render")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Previous/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Next/i })).toBeEnabled();

    render(<Pagination page={2} totalPages={2} totalItems={24} onPageChange={onPageChange} />);
    const nextButtons = screen.getAllByRole("button", { name: /Next/i });
    expect(nextButtons[1]).toBeDisabled();
  });
});
