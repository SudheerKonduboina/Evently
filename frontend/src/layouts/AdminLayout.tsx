import {
  CalendarCog,
  Eye,
  LayoutDashboard,
  LogOut,
  Menu,
  PlusCircle,
  QrCode,
  Ticket,
  X,
} from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";

import { Button } from "../components/ui/Button";
import { envConfig } from "../config/env";
import { ROUTES } from "../routes/paths";
import { useAuthStore } from "../stores/auth.store";

function sidebarLinkClass(isActive: boolean): string {
  return isActive
    ? "flex items-center gap-2.5 rounded-lg bg-indigo-50 px-3 py-2 text-sm font-semibold text-indigo-700"
    : "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 hover:text-slate-900";
}

export function AdminLayout() {
  const navigate = useNavigate();
  const user = useAuthStore((state) => state.user);
  const logout = useAuthStore((state) => state.logout);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const handleLogout = async () => {
    setDrawerOpen(false);
    await logout();
    navigate(ROUTES.login, { replace: true });
  };

  const navItems = (
    <nav aria-label="Administrator navigation" className="space-y-1">
      <NavLink
        to={ROUTES.admin}
        end
        onClick={() => setDrawerOpen(false)}
        className={({ isActive }) => sidebarLinkClass(isActive)}
      >
        <LayoutDashboard className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span>Dashboard</span>
      </NavLink>
      <NavLink
        to={ROUTES.adminEvents}
        end
        onClick={() => setDrawerOpen(false)}
        className={({ isActive }) => sidebarLinkClass(isActive)}
      >
        <CalendarCog className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span>Manage Events</span>
      </NavLink>
      <NavLink
        to={ROUTES.createEvent}
        onClick={() => setDrawerOpen(false)}
        className={({ isActive }) => sidebarLinkClass(isActive)}
      >
        <PlusCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span>Create Event</span>
      </NavLink>
      <NavLink
        to={ROUTES.verifyTickets}
        onClick={() => setDrawerOpen(false)}
        className={({ isActive }) => sidebarLinkClass(isActive)}
      >
        <QrCode className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span>Verify QR Tickets</span>
      </NavLink>

      <div className="my-3 border-t border-slate-200 pt-3">
        <Link
          to={ROUTES.events}
          onClick={() => setDrawerOpen(false)}
          className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 hover:text-slate-900"
        >
          <Eye className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>Customer View</span>
        </Link>
      </div>
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-200 bg-white lg:flex">
        <div className="flex h-16 items-center gap-2.5 border-b border-slate-200 px-5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white">
            <Ticket className="h-5 w-5" aria-hidden="true" />
          </span>
          <div>
            <p className="text-sm font-bold text-slate-900">{envConfig.appName}</p>
            <p className="text-xs font-medium text-indigo-600">Admin Console</p>
          </div>
        </div>
        <div className="flex-1 p-4">{navItems}</div>
        <div className="border-t border-slate-200 p-4">
          {user ? (
            <div className="mb-3">
              <p className="text-sm font-semibold text-slate-900">{user.name}</p>
              <p className="truncate text-xs text-slate-500">{user.email}</p>
            </div>
          ) : null}
          <Button
            variant="outline"
            size="sm"
            className="w-full"
            onClick={() => void handleLogout()}
            leftIcon={<LogOut className="h-4 w-4" aria-hidden="true" />}
          >
            Sign out
          </Button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b border-slate-200 bg-white px-4 lg:hidden">
          <Link to={ROUTES.admin} className="flex items-center gap-2 font-bold text-slate-900">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Ticket className="h-4 w-4" aria-hidden="true" />
            </span>
            <span>{envConfig.appName} Admin</span>
          </Link>
          <button
            type="button"
            onClick={() => setDrawerOpen((prev) => !prev)}
            aria-label={drawerOpen ? "Close admin menu" : "Open admin menu"}
            aria-expanded={drawerOpen}
            className="rounded-lg p-2 text-slate-700 hover:bg-slate-100"
          >
            {drawerOpen ? <X className="h-6 w-6" /> : <Menu className="h-6 w-6" />}
          </button>
        </header>

        {drawerOpen ? (
          <div className="border-b border-slate-200 bg-white p-4 lg:hidden">
            {navItems}
            <Button
              variant="outline"
              size="sm"
              className="mt-3 w-full"
              onClick={() => void handleLogout()}
              leftIcon={<LogOut className="h-4 w-4" aria-hidden="true" />}
            >
              Sign out
            </Button>
          </div>
        ) : null}

        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
