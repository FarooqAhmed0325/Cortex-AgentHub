export class ApiError extends Error {
  status: number;
  code: string;
  details?: unknown;
  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

// The access token lives only in memory (never localStorage). The refresh token is an httpOnly cookie.
let accessToken: string | null = null;
let workspaceId: string | null = null;
let refreshing: Promise<boolean> | null = null;
let onSessionExpired: (() => void) | null = null;

export const setAccessToken = (t: string | null) => { accessToken = t; };
export const setWorkspaceId = (id: string | null) => { workspaceId = id; };
export const setSessionExpiredHandler = (fn: () => void) => { onSessionExpired = fn; };

interface ErrorBody { error?: { code?: string; message?: string; details?: unknown } }

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (workspaceId) headers["X-Workspace-Id"] = workspaceId;
  return fetch(`/api/v1${path}`, {
    method, headers, credentials: "same-origin", body: body === undefined ? undefined : JSON.stringify(body),
  });
}

/** Exchange the refresh cookie for a new access token. Single-flight so parallel 401s refresh only once. */
export function tryRefresh(): Promise<boolean> {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const res = await fetch("/api/v1/auth/refresh", { method: "POST", credentials: "same-origin" });
        if (!res.ok) return false;
        accessToken = ((await res.json()) as { access_token: string }).access_token;
        return true;
      } catch {
        return false;
      } finally {
        setTimeout(() => { refreshing = null; }, 0);
      }
    })();
  }
  return refreshing;
}

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await send(method, path, body);
    if (res.status === 401 && !path.startsWith("/auth/")) {
      if (await tryRefresh()) res = await send(method, path, body);
      else onSessionExpired?.();
    }
  } catch {
    throw new ApiError(0, "network_error", "Cannot reach the server. Check your connection and try again.");
  }
  if (!res.ok) {
    let parsed: ErrorBody = {};
    try { parsed = (await res.json()) as ErrorBody; } catch { /* non-JSON error body */ }
    throw new ApiError(res.status, parsed.error?.code ?? "error", parsed.error?.message ?? `Request failed (${res.status})`, parsed.error?.details);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const get = <T,>(path: string) => api<T>("GET", path);
export const post = <T,>(path: string, body?: unknown) => api<T>("POST", path, body ?? {});
export const put = <T,>(path: string, body: unknown) => api<T>("PUT", path, body);
export const patch = <T,>(path: string, body: unknown) => api<T>("PATCH", path, body);
export const del = (path: string) => api<void>("DELETE", path);

/** Human-readable message for any thrown value, including field-level validation details. */
export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) {
    const d = e.details;
    if (Array.isArray(d) && d.length) {
      return d.map((x) => (typeof x === "string" ? x : `${(x as { field?: string }).field ?? ""}: ${(x as { message?: string }).message ?? ""}`)).join("; ");
    }
    return e.message;
  }
  return e instanceof Error ? e.message : "Something went wrong";
}
