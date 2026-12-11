import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";

import { Alert } from "../../../components/feedback/Alert";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { AuthLayout } from "../../../layouts/AuthLayout";
import { ROUTES } from "../../../routes/paths";
import { useAuthStore } from "../../../stores/auth.store";
import { normalizeApiError, sanitizeReturnPath } from "../../../utils/errors";
import { loginSchema, type LoginFormValues } from "../schemas/auth.schemas";
import { loginUser } from "../services/auth.service";

interface LoginLocationState {
  registeredEmail?: string;
}

export function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const setSession = useAuthStore((state) => state.setSession);
  const [serverError, setServerError] = useState<string | null>(null);

  const locationState = location.state as LoginLocationState | null;

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: {
      email: locationState?.registeredEmail ?? "",
      password: "",
    },
  });

  const onSubmit = async (values: LoginFormValues) => {
    setServerError(null);
    try {
      const payload = await loginUser(values);
      setSession(payload);

      if (payload.user.role === "admin") {
        navigate(ROUTES.admin, { replace: true });
        return;
      }

      const returnTo = sanitizeReturnPath(searchParams.get("returnTo"), ROUTES.events);
      navigate(returnTo.startsWith("/admin") ? ROUTES.events : returnTo, { replace: true });
    } catch (error) {
      setServerError(normalizeApiError(error).message);
    }
  };

  return (
    <AuthLayout
      title="Sign in to your account"
      subtitle="Access upcoming events, seat availability, and your digital tickets."
    >
      <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        {serverError ? <Alert tone="error">{serverError}</Alert> : null}

        <Input
          label="Email address"
          type="email"
          autoComplete="email"
          required
          placeholder="you@example.com"
          error={errors.email?.message}
          {...register("email")}
        />

        <Input
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          placeholder="Enter your password"
          error={errors.password?.message}
          {...register("password")}
        />

        <Button
          type="submit"
          className="w-full"
          isLoading={isSubmitting}
          loadingText="Signing in..."
        >
          Sign in
        </Button>

        <p className="pt-2 text-center text-sm text-slate-600">
          New to Evently?{" "}
          <Link
            to={ROUTES.register}
            className="font-semibold text-indigo-600 hover:text-indigo-700"
          >
            Create an account
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
