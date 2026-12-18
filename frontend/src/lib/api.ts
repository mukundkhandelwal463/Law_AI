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

export type HealthResponse = z.infer<typeof HealthResponseSchema>;
export type ReadinessResponse = z.infer<typeof ReadinessResponseSchema>;
export type SystemStatusResponse = z.infer<typeof SystemStatusResponseSchema>;

export class ApiClientError extends Error {
  readonly statusCode: number;

  constructor(message: string, statusCode: number) {
    super(message);
    this.name = "ApiClientError";
    this.statusCode = statusCode;
  }
}

async function fetchJson<T>(
  path: string,
  schema: z.ZodType<T>,
  allowDegradedStatus = false
): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { Accept: "application/json" },
  });

  if (!response.ok && !(allowDegradedStatus && response.status === 503)) {
    throw new ApiClientError(
      `API request failed (${response.status})`,
      response.status
    );
  }

  const raw: unknown = await response.json();
  return schema.parse(raw);
}

export function fetchHealth(): Promise<HealthResponse> {
  return fetchJson("/health", HealthResponseSchema);
}

export function fetchReadiness(): Promise<ReadinessResponse> {
  return fetchJson("/ready", ReadinessResponseSchema, true);
}

export function fetchSystemStatus(): Promise<SystemStatusResponse> {
  return fetchJson("/system/status", SystemStatusResponseSchema);
}
