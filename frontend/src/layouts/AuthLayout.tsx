import { Ticket } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { envConfig } from "../config/env";
import { ROUTES } from "../routes/paths";

interface AuthLayoutProps {
  title: string;
  subtitle: string;
  children: ReactNode;
}

export function AuthLayout({ title, subtitle, children }: AuthLayoutProps) {
  return (
    <main className="flex min-h-screen flex-col justify-center bg-slate-50 px-4 py-10 sm:px-6 lg:px-8">
      <div className="mx-auto w-full max-w-md">
        <div className="mb-8 text-center">
          <Link
            to={ROUTES.home}
            className="inline-flex items-center gap-2.5 text-xl font-bold tracking-tight text-slate-900"
          >
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs">
              <Ticket className="h-5 w-5" aria-hidden="true" />
            </span>
            <span>{envConfig.appName}</span>
          </Link>
          <h1 className="mt-5 text-2xl font-bold tracking-tight text-slate-900">
            {title}
          </h1>
          <p className="mt-1.5 text-sm text-slate-600">{subtitle}</p>
        </div>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs sm:p-8">
          {children}
        </section>
      </div>
    </main>
  );
}
