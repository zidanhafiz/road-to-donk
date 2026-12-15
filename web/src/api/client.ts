import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];

/** Typed client for the local API. `baseUrl` "/" = same origin (Vite proxies /api in development). */
export function makeApi(baseUrl = "/", fetchImpl?: typeof fetch) {
  return createClient<paths>({
    baseUrl,
    ...(fetchImpl ? { fetch: fetchImpl } : {}),
    // The API refuses writes a browser could send cross-site without a CORS preflight (see
    // api/app.py). This header forces one, so it covers JSON, uploads and bodyless POSTs alike.
    headers: { "X-Requested-With": "road-to-donk" },
  });
}

export const api = makeApi();

/** An API error with its HTTP status and the API's `detail` message. */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
  }
}

function detailOf(error: unknown): string {
  if (error && typeof error === "object" && "detail" in error) {
    const d = (error as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map((x) => (x && typeof x === "object" && "msg" in x ? String(x.msg) : String(x))).join("; ");
  }
  return typeof error === "string" ? error : "request failed";
}

/** Unwrap an openapi-fetch result: the data, or throw ApiError (TanStack Query shows it as an error). */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || !result.response.ok) {
    throw new ApiError(result.response.status, detailOf(result.error));
  }
  return result.data as T;
}
