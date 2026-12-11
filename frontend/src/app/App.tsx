import { RouterProvider } from "react-router-dom";

import { AppErrorBoundary } from "../components/feedback/AppErrorBoundary";
import { OfflineBanner } from "../components/feedback/OfflineBanner";
import { ToastContainer } from "../components/feedback/ToastContainer";
import { SessionInitializer } from "../routes/RouteGuards";
import { router } from "./router";

export function App() {
  return (
    <AppErrorBoundary>
      <OfflineBanner />
      <SessionInitializer>
        <RouterProvider router={router} />
      </SessionInitializer>
      <ToastContainer />
    </AppErrorBoundary>
  );
}
