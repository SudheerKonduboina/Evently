import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router-dom";

import { Alert } from "../../../components/feedback/Alert";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { AuthLayout } from "../../../layouts/AuthLayout";
import { ROUTES } from "../../../routes/paths";
import { useUiStore } from "../../../stores/ui.store";
import { normalizeApiError } from "../../../utils/errors";
import { registerSchema, type RegisterFormValues } from "../schemas/auth.schemas";
import { registerUser } from "../services/auth.service";

export function RegisterPage() {
  const navigate = useNavigate();
  const addToast = useUiStore((state) => state.addToast);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      name: "",
      email: "",
      password: "",
      confirmPassword: "",
    },
  });

  const onSubmit = async (values: RegisterFormValues) => {
    setServerError(null);
    try {
      const user = await registerUser({
        name: values.name,
        email: values.email,
        password: values.password,
      });
      addToast({
        kind: "success",
        title: "Account created successfully",
        description: `Sign in with ${user.email} to explore events.`,
      });
      navigate(ROUTES.login, {
        replace: true,
        state: { registeredEmail: user.email },
      });
    } catch (error) {
      setServerError(normalizeApiError(error).message);
    }
  };

  return (
    <AuthLayout
      title="Create your customer account"
      subtitle="Register once to discover events, reserve seats, and download QR tickets."
    >
      <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        {serverError ? <Alert tone="error">{serverError}</Alert> : null}

        <Input
          label="Full name"
          type="text"
          autoComplete="name"
          required
          placeholder="Aarav Sharma"
          error={errors.name?.message}
          {...register("name")}
        />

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
          autoComplete="new-password"
          required
          placeholder="At least 15 characters"
          helperText="Minimum 15 characters for account protection."
          error={errors.password?.message}
          {...register("password")}
        />

        <Input
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          required
          placeholder="Re-enter your password"
          error={errors.confirmPassword?.message}
          {...register("confirmPassword")}
        />

        <Button
          type="submit"
          className="w-full"
          isLoading={isSubmitting}
          loadingText="Creating account..."
        >
          Create account
        </Button>

        <p className="pt-2 text-center text-sm text-slate-600">
          Already have an account?{" "}
          <Link
            to={ROUTES.login}
            className="font-semibold text-indigo-600 hover:text-indigo-700"
          >
            Sign in
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
