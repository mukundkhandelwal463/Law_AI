import { z } from "zod";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

export const AdapterHealthSchema = z.object({
  status: z.string(),
  backend: z.string(),
  detail: z.string().nullable().optional(),
});

export const HealthResponseSchema = z.object({
  status: z.literal("ok"),
  app: z.string(),
  version: z.string(),
  environment: z.string(),
  timestamp: z.string(),
});

export const ReadinessResponseSchema = z.object({
  status: z.enum(["ready", "degraded"]),
  checks: z.record(AdapterHealthSchema),
  timestamp: z.string(),
});

export const ModuleStatusSchema = z.object({
  key: z.string(),
  name: z.string(),
  phase: z.number(),
  status: z.enum(["active", "planned"]),
  summary: z.string(),
});

export const SystemStatusResponseSchema = z.object({
  app: z.string(),
  version: z.string(),
  edition: z.literal("online"),
  offline_ready_architecture: z.boolean(),
  llm_mode: z.string(),
  corpus_counts: z.object({
    constitution_articles: z.number(),
    legislation_acts: z.number(),
    judgments: z.number(),
    books: z.number(),
  }),
  modules: z.array(ModuleStatusSchema),
  disclosures: z.array(z.string()),
});

export const UserRoleSchema = z.enum(["user", "advocate", "reviewer", "admin", "super_admin"]);
export const UserStatusSchema = z.enum(["pending_verification", "active", "suspended"]);

export const UserPublicSchema = z.object({
  id: z.string(),
  email: z.string().email(),
  full_name: z.string(),
  role: UserRoleSchema,
  status: UserStatusSchema,
  mfa_enabled: z.boolean(),
  email_verified_at: z.string().nullable(),
  created_at: z.string(),
});

export const AuthSessionResponseSchema = z.object({
  user: UserPublicSchema,
  csrf_token: z.string(),
});

export const SignupResponseSchema = z.object({
  user: UserPublicSchema,
  email_verification_sent: z.boolean(),
  delivery_mode: z.string(),
  message: z.string(),
});

export const MessageResponseSchema = z.object({
  message: z.string(),
});

export const MFASetupResponseSchema = z.object({
  secret: z.string(),
  provisioning_uri: z.string(),
});

export const AdminOverviewSchema = z.object({
  total_users: z.number(),
  active_users: z.number(),
  pending_verifications: z.number(),
  active_sessions: z.number(),
  audit_events_count: z.number(),
  admin_mfa_enabled_count: z.number(),
});

export const PaginatedUsersSchema = z.object({
  items: z.array(UserPublicSchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export const AuditLogItemSchema = z.object({
  id: z.string(),
  actor_id: z.string().nullable(),
  action: z.string(),
  entity: z.string(),
  entity_id: z.string().nullable(),
  before_json: z.record(z.unknown()).nullable(),
  after_json: z.record(z.unknown()).nullable(),
  request_id: z.string(),
  created_at: z.string(),
});

export const PaginatedAuditLogsSchema = z.object({
  items: z.array(AuditLogItemSchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export const ErrorEnvelopeSchema = z.object({
  code: z.string(),
  message: z.string(),
  request_id: z.string(),
});

export type HealthResponse = z.infer<typeof HealthResponseSchema>;
export type ReadinessResponse = z.infer<typeof ReadinessResponseSchema>;
export type SystemStatusResponse = z.infer<typeof SystemStatusResponseSchema>;
export type UserRole = z.infer<typeof UserRoleSchema>;
export type UserStatus = z.infer<typeof UserStatusSchema>;
export type UserPublic = z.infer<typeof UserPublicSchema>;
export type AuthSessionResponse = z.infer<typeof AuthSessionResponseSchema>;
export type SignupResponse = z.infer<typeof SignupResponseSchema>;
export type MessageResponse = z.infer<typeof MessageResponseSchema>;
export type MFASetupResponse = z.infer<typeof MFASetupResponseSchema>;
export type AdminOverviewResponse = z.infer<typeof AdminOverviewSchema>;
export type PaginatedUsersResponse = z.infer<typeof PaginatedUsersSchema>;
export type PaginatedAuditLogsResponse = z.infer<typeof PaginatedAuditLogsSchema>;

let inMemoryCsrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  const match = document.cookie
    .split("; ")
    .find((entry) => entry.startsWith("bharatlaw_csrf="));
  if (!match) {
    return null;
  }
  return decodeURIComponent(match.split("=").slice(1).join("="));
}

export class ApiClientError extends Error {
  readonly statusCode: number;
  readonly code: string;
  readonly requestId: string;

  constructor(
    message: string,
    statusCode: number,
    code = "api_error",
    requestId = "unknown"
  ) {
    super(message);
    this.name = "ApiClientError";
    this.statusCode = statusCode;
    this.code = code;
    this.requestId = requestId;
  }
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  allowDegradedStatus?: boolean;
}

async function requestJson<T>(
  path: string,
  schema: z.ZodType<T>,
  options: RequestOptions = {}
): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = {
    Accept: "application/json",
  };

  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  if (method !== "GET") {
    const csrf = readCsrfCookie() ?? inMemoryCsrfToken;
    if (csrf) {
      headers["X-CSRF-Token"] = csrf;
    }
  }

  const response = await fetch(`${API_BASE}${path}`, {
    method,
    credentials: "include",
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });

  if (!response.ok && !(options.allowDegradedStatus && response.status === 503)) {
    let errorMessage = `Request failed (${response.status})`;
    let errorCode = `http_${response.status}`;
    let requestId = response.headers.get("X-Request-ID") ?? "unknown";
    try {
      const errRaw: unknown = await response.json();
      const parsed = ErrorEnvelopeSchema.safeParse(errRaw);
      if (parsed.success) {
        errorMessage = parsed.data.message;
        errorCode = parsed.data.code;
        requestId = parsed.data.request_id;
      }
    } catch {
      // Fall back to HTTP status message if response body is not JSON
    }
    throw new ApiClientError(errorMessage, response.status, errorCode, requestId);
  }

  const raw: unknown = await response.json();
  return schema.parse(raw);
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson("/health", HealthResponseSchema);
}

export function fetchReadiness(): Promise<ReadinessResponse> {
  return requestJson("/ready", ReadinessResponseSchema, { allowDegradedStatus: true });
}

export function fetchSystemStatus(): Promise<SystemStatusResponse> {
  return requestJson("/system/status", SystemStatusResponseSchema);
}

export function signupAccount(payload: {
  email: string;
  full_name: string;
  password: string;
  role: "user" | "advocate";
  accepted_online_notice: boolean;
}): Promise<SignupResponse> {
  return requestJson("/auth/signup", SignupResponseSchema, {
    method: "POST",
    body: payload,
  });
}

export function verifyEmailToken(token: string): Promise<MessageResponse> {
  return requestJson("/auth/verify-email", MessageResponseSchema, {
    method: "POST",
    body: { token },
  });
}

export function resendVerificationEmail(email: string): Promise<MessageResponse> {
  return requestJson("/auth/resend-verification", MessageResponseSchema, {
    method: "POST",
    body: { email },
  });
}

export async function loginAccount(payload: {
  email: string;
  password: string;
  totp_code?: string;
}): Promise<AuthSessionResponse> {
  const data = await requestJson("/auth/login", AuthSessionResponseSchema, {
    method: "POST",
    body: payload,
  });
  setCsrfToken(data.csrf_token);
  return data;
}

export async function fetchCurrentSession(): Promise<AuthSessionResponse> {
  const data = await requestJson("/auth/me", AuthSessionResponseSchema);
  setCsrfToken(data.csrf_token);
  return data;
}

export async function logoutAccount(): Promise<MessageResponse> {
  const data = await requestJson("/auth/logout", MessageResponseSchema, {
    method: "POST",
  });
  setCsrfToken(null);
  return data;
}

export function forgotPasswordRequest(email: string): Promise<MessageResponse> {
  return requestJson("/auth/forgot-password", MessageResponseSchema, {
    method: "POST",
    body: { email },
  });
}

export function resetPasswordConfirm(payload: {
  token: string;
  new_password: string;
}): Promise<MessageResponse> {
  return requestJson("/auth/reset-password", MessageResponseSchema, {
    method: "POST",
    body: payload,
  });
}

export function setupMfa(): Promise<MFASetupResponse> {
  return requestJson("/auth/mfa/setup", MFASetupResponseSchema, { method: "POST" });
}

export function verifyMfa(code: string): Promise<MessageResponse> {
  return requestJson("/auth/mfa/verify", MessageResponseSchema, {
    method: "POST",
    body: { code },
  });
}

export function fetchAdminOverview(): Promise<AdminOverviewResponse> {
  return requestJson("/admin/overview", AdminOverviewSchema);
}

export function fetchAdminUsers(page = 1, pageSize = 20): Promise<PaginatedUsersResponse> {
  return requestJson(`/admin/users?page=${page}&page_size=${pageSize}`, PaginatedUsersSchema);
}

export function updateAdminUser(
  userId: string,
  payload: { role?: UserRole; status?: UserStatus; reason: string }
): Promise<UserPublic> {
  return requestJson(`/admin/users/${userId}/role`, UserPublicSchema, {
    method: "PATCH",
    body: payload,
  });
}

export function fetchAdminAuditLogs(
  page = 1,
  pageSize = 25
): Promise<PaginatedAuditLogsResponse> {
  return requestJson(
    `/admin/audit-logs?page=${page}&page_size=${pageSize}`,
    PaginatedAuditLogsSchema
  );
}
