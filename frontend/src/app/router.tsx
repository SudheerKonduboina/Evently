import { lazy, Suspense } from "react";
import { createBrowserRouter } from "react-router-dom";

import { Spinner } from "../components/ui/Spinner";
import { AdminLayout } from "../layouts/AdminLayout";
import { CustomerLayout } from "../layouts/CustomerLayout";
import { ForbiddenPage } from "../pages/ForbiddenPage";
import { NotFoundPage } from "../pages/NotFoundPage";
import {
  AdminRoute,
  GuestRoute,
  ProtectedRoute,
  RootRedirect,
} from "../routes/RouteGuards";
import { ROUTES } from "../routes/paths";

const LoginPage = lazy(() =>
  import("../features/auth/pages/LoginPage").then((m) => ({ default: m.LoginPage })),
);
const RegisterPage = lazy(() =>
  import("../features/auth/pages/RegisterPage").then((m) => ({
    default: m.RegisterPage,
  })),
);
const EventsDiscoveryPage = lazy(() =>
  import("../features/events/pages/EventsDiscoveryPage").then((m) => ({
    default: m.EventsDiscoveryPage,
  })),
);
const EventDetailsPage = lazy(() =>
  import("../features/events/pages/EventDetailsPage").then((m) => ({
    default: m.EventDetailsPage,
  })),
);
const MyBookingsPage = lazy(() =>
  import("../features/bookings/pages/MyBookingsPage").then((m) => ({
    default: m.MyBookingsPage,
  })),
);
const BookingDetailsPage = lazy(() =>
  import("../features/bookings/pages/BookingDetailsPage").then((m) => ({
    default: m.BookingDetailsPage,
  })),
);
const AdminDashboardPage = lazy(() =>
  import("../features/admin/pages/AdminDashboardPage").then((m) => ({
    default: m.AdminDashboardPage,
  })),
);
const AdminEventsPage = lazy(() =>
  import("../features/admin/pages/AdminEventsPage").then((m) => ({
    default: m.AdminEventsPage,
  })),
);
const AdminEventFormPage = lazy(() =>
  import("../features/admin/pages/AdminEventFormPage").then((m) => ({
    default: m.AdminEventFormPage,
  })),
);
const AdminVerifyTicketPage = lazy(() =>
  import("../features/admin/pages/AdminVerifyTicketPage").then((m) => ({
    default: m.AdminVerifyTicketPage,
  })),
);

function RouteLoadingFallback() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center">
      <Spinner size="md" label="Loading view" />
    </div>
  );
}

export const routeConfig = [
  {
    path: ROUTES.home,
    element: <RootRedirect />,
  },
  {
    element: <GuestRoute />,
    children: [
      {
        path: ROUTES.login,
        element: (
          <Suspense fallback={<RouteLoadingFallback />}>
            <LoginPage />
          </Suspense>
        ),
      },
      {
        path: ROUTES.register,
        element: (
          <Suspense fallback={<RouteLoadingFallback />}>
            <RegisterPage />
          </Suspense>
        ),
      },
    ],
  },
  {
    element: <ProtectedRoute />,
    children: [
      {
        element: <CustomerLayout />,
        children: [
          {
            path: ROUTES.events,
            element: (
              <Suspense fallback={<RouteLoadingFallback />}>
                <EventsDiscoveryPage />
              </Suspense>
            ),
          },
          {
            path: "/events/:eventId",
            element: (
              <Suspense fallback={<RouteLoadingFallback />}>
                <EventDetailsPage />
              </Suspense>
            ),
          },
          {
            path: ROUTES.bookings,
            element: (
              <Suspense fallback={<RouteLoadingFallback />}>
                <MyBookingsPage />
              </Suspense>
            ),
          },
          {
            path: "/bookings/:bookingId",
            element: (
              <Suspense fallback={<RouteLoadingFallback />}>
                <BookingDetailsPage />
              </Suspense>
            ),
          },
        ],
      },
    ],
  },
  {
    element: <AdminRoute />,
    children: [
      {
        element: <AdminLayout />,
        children: [
          {
            path: ROUTES.admin,
            element: (
              <Suspense fallback={<RouteLoadingFallback />}>
                <AdminDashboardPage />
              </Suspense>
            ),
          },
          {
            path: ROUTES.adminEvents,
            element: (
              <Suspense fallback={<RouteLoadingFallback />}>
                <AdminEventsPage />
              </Suspense>
            ),
          },
          {
            path: ROUTES.createEvent,
            element: (
              <Suspense fallback={<RouteLoadingFallback />}>
                <AdminEventFormPage mode="create" />
              </Suspense>
            ),
          },
          {
            path: "/admin/events/:eventId/edit",
            element: (
              <Suspense fallback={<RouteLoadingFallback />}>
                <AdminEventFormPage mode="edit" />
              </Suspense>
            ),
          },
          {
            path: ROUTES.verifyTickets,
            element: (
              <Suspense fallback={<RouteLoadingFallback />}>
                <AdminVerifyTicketPage />
              </Suspense>
            ),
          },
        ],
      },
    ],
  },
  {
    path: ROUTES.forbidden,
    element: <ForbiddenPage />,
  },
  {
    path: "*",
    element: <NotFoundPage />,
  },
];

export const router = createBrowserRouter(routeConfig);
