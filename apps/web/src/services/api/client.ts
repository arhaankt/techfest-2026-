export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (!configured) {
    return "http://localhost:8000";
  }
  return configured.replace(/\/+$/, "");
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit & { timeoutMs?: number } = {},
): Promise<{ data: T; latencyMs: number }> {
  const baseUrl = getApiBaseUrl();
  const isLocal = baseUrl.includes("localhost") || baseUrl.includes("127.0.0.1");
  const { timeoutMs = isLocal ? 5000 : 25000, headers, ...rest } = init;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const startedAt = performance.now();

  try {
    const normalizedPath = path.startsWith("/") ? path : `/${path}`;
    const response = await fetch(`${getApiBaseUrl()}${normalizedPath}`, {
      ...rest,
      cache: "no-store",
      headers: {
        Accept: "application/json",
        ...headers,
      },
      signal: controller.signal,
    });

    const latencyMs = Math.round(performance.now() - startedAt);

    if (!response.ok) {
      throw new ApiError(
        `API request failed with status ${response.status}`,
        response.status,
      );
    }

    const data = (await response.json()) as T;
    return { data, latencyMs };
  } finally {
    clearTimeout(timer);
  }
}
