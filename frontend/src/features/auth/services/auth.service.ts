import { apiClient } from "../../../services/apiClient";
import type { ApiSuccessResponse } from "../../../types/api";
import type {
  AuthTokenPayload,
  LoginRequest,
  RegisterRequest,
  UserPublic,
} from "../../../types/auth";

export async function registerUser(payload: RegisterRequest): Promise<UserPublic> {
  const response = await apiClient.post<ApiSuccessResponse<UserPublic>>(
    "/auth/register",
    payload,
  );
  return response.data.data;
}

export async function loginUser(payload: LoginRequest): Promise<AuthTokenPayload> {
  const response = await apiClient.post<ApiSuccessResponse<AuthTokenPayload>>(
    "/auth/login",
    payload,
  );
  return response.data.data;
}

export async function fetchCurrentUser(): Promise<UserPublic> {
  const response = await apiClient.get<ApiSuccessResponse<UserPublic>>("/auth/me");
  return response.data.data;
}
