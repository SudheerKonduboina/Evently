export type UserRole = "user" | "admin";

export type SessionStatus =
  | "initializing"
  | "authenticated"
  | "unauthenticated"
  | "recovery-error";

export interface UserPublic {
  id: string;
  name: string;
  email: string;
  role: UserRole;
}

export interface AuthTokenPayload {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: UserPublic;
}

export interface RegisterRequest {
  name: string;
  email: string;
  password: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}
