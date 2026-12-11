import { LogOut, Menu, ShieldCheck, Ticket, X } from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";

import { envConfig } from "../config/env";
import { ROUTES } from "../routes/paths";
import { useAuthStore } from "../stores/auth.store";
import { Button } from "../components/ui/Button";

function navLinkClass(isActive: boolean): string {
  return isActive
    ? "rounded-lg bg-indigo-50 px-3 py-2 text-sm font-semibold text-indigo-700"
    : "rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 hover:text-slate-900";
}

export function CustomerLayout() {
  const navigate = useNavigate();
  const user = useAuthStore((state) => state.user);
  const logout = useAuthStore((state) => state.logout);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const handleLogout = async () => {
    setMobileMenuOpen(false);
    await logout();
    navigate(ROUTES.login, { replace: true });
  };

  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur-xs">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-6">
            <Link
              to={ROUTES.events}
              className="flex items-center gap-2.5 text-lg font-bold tracking-tight text-slate-900"
            >
              <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs">
                <Ticket className="h-5 w-5" aria-hidden="true" />
              </span>
              <span>{envConfig.appName}</span>
            </Link>

            <nav aria-label="Primary navigation" className="hidden items-center gap-1 md:flex">
              <NavLink
                to={ROUTES.events}
                className={({ isActive }) => navLinkClass(isActive)}
              >
                Explore Events
              </NavLink>
              <NavLink
                to={ROUTES.bookings}
                className={({ isActive }) => navLinkClass(isActive)}
              >
                My Bookings
              </NavLink>
              {user?.role === "admin" ? (
                <NavLink
                  to={ROUTES.admin}
                  className={({ isActive }) => navLinkClass(isActive)}
                >
                  <span className="inline-flex items-center gap-1.5">
                    <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                    Admin Console
                  </span>
                </NavLink>
              ) : null}
            </nav>
          </div>

          <div className="hidden items-center gap-4 md:flex">
            {user ? (
              <div className="text-right">
                <p className="text-sm font-semibold text-slate-900">{user.name}</p>
                <p className="text-xs text-slate-500">{user.email}</p>
              </div>
            ) : null}
            <Button
              variant="outline"
              size="sm"
              onClick={() => void handleLogout()}
              leftIcon={<LogOut className="h-4 w-4" aria-hidden="true" />}
            >
              Sign out
            </Button>
          </div>

          <button
            type="button"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={mobileMenuOpen}
            className="inline-flex items-center justify-center rounded-lg p-2 text-slate-700 hover:bg-slate-100 md:hidden"
          >
            {mobileMenuOpen ? (
              <X className="h-6 w-6" aria-hidden="true" />
            ) : (
              <Menu className="h-6 w-6" aria-hidden="true" />
            )}
          </button>
        </div>

        {mobileMenuOpen ? (
          <div className="border-t border-slate-200 bg-white px-4 py-4 md:hidden">
            <nav aria-label="Mobile navigation" className="flex flex-col gap-1.5">
              <NavLink
                to={ROUTES.events}
                onClick={() => setMobileMenuOpen(false)}
                className={({ isActive }) => navLinkClass(isActive)}
              >
                Explore Events
              </NavLink>
              <NavLink
                to={ROUTES.bookings}
                onClick={() => setMobileMenuOpen(false)}
                className={({ isActive }) => navLinkClass(isActive)}
              >
                My Bookings
              </NavLink>
              {user?.role === "admin" ? (
                <NavLink
                  to={ROUTES.admin}
                  onClick={() => setMobileMenuOpen(false)}
                  className={({ isActive }) => navLinkClass(isActive)}
                >
                  Admin Console
                </NavLink>
              ) : null}
            </nav>
            <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-4">
              {user ? (
                <div>
                  <p className="text-sm font-semibold text-slate-900">{user.name}</p>
                  <p className="text-xs text-slate-500">{user.email}</p>
                </div>
              ) : null}
              <Button
                variant="outline"
                size="sm"
                onClick={() => void handleLogout()}
                leftIcon={<LogOut className="h-4 w-4" aria-hidden="true" />}
              >
                Sign out
              </Button>
            </div>
          </div>
        ) : null}
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6 lg:px-8">
        <Outlet />
      </main>

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-2 px-4 py-5 text-xs text-slate-500 sm:flex-row sm:px-6 lg:px-8">
          <p>{envConfig.appName} — Event Ticket Booking System</p>
          <p>All times displayed in Asia/Kolkata (IST) · Prices in INR</p>
        </div>
      </footer>
    </div>
  );
}
