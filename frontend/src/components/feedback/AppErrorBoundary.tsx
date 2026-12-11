import { Component, type ErrorInfo, type ReactNode } from "react";

import { Button } from "../ui/Button";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
}

export class AppErrorBoundary extends Component<Props, State> {
  public state: State = { hasError: false };

  public static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  public componentDidCatch(error: Error, info: ErrorInfo): void {
    if (import.meta.env.DEV) {
      console.error("Unhandled UI error:", error.message, info.componentStack);
    }
  }

  private handleRetry = (): void => {
    this.setState({ hasError: false });
  };

  private handleReload = (): void => {
    this.setState({ hasError: false });
    window.location.assign("/");
  };

  public render(): ReactNode {
    if (this.state.hasError) {
      return (
        <main className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
          <div className="max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
            <h1 className="text-xl font-bold text-slate-900">
              Something went wrong
            </h1>
            <p className="mt-2 text-sm text-slate-600">
              An unexpected error occurred while rendering this view. No unsaved
              changes were submitted.
            </p>
            <div className="mt-6 flex flex-wrap justify-center gap-3">
              <Button onClick={this.handleRetry}>Try Again</Button>
              <Button variant="outline" onClick={this.handleReload}>
                Return to home
              </Button>
            </div>
          </div>
        </main>
      );
    }

    return this.props.children;
  }
}
