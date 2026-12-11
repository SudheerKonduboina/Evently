import { RouterProvider } from "react-router-dom";

import { AppErrorBoundary } from "../components/feedback/AppErrorBoundary";
import { ToastContainer } from "../components/feedback/ToastContainer";
import { SessionInitializer } from "../routes/RouteGuards";
import { router } from "./router";

export function App() {
  return (
    <AppErrorBoundary>
      <SessionInitializer>
        <RouterProvider router={router} />
      </SessionInitializer>
      <ToastContainer />
    </AppErrorBoundary>
  );
}
