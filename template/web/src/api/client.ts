import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

type Schemas = components["schemas"];
export type User = Schemas["UserInfo"];
export type Store = Schemas["Store"];
export type Category = Schemas["Category"];
export type Cell = Schemas["Cell"];
export type Target = Schemas["Target"];
export type HistoryItem = Schemas["HistoryItem"];

export const api = createClient<paths>({
  baseUrl: globalThis.location.origin,
  // Looked up on every call, so that tests can replace it.
  fetch: (request) => globalThis.fetch(request),
});

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** The error to show for a response that is not the one we hoped for. */
export function failure(response: Response, body: unknown): ApiError {
  const detail =
    typeof body === "object" && body !== null && "detail" in body ? body.detail : undefined;
  const fallback = `The server answered with an error (${response.status}).`;
  return new ApiError(response.status, typeof detail === "string" ? detail : fallback);
}

/** Returns the data of a successful call and throws an `ApiError` for any other. */
export async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await call;
  if (!response.ok) throw failure(response, error);
  return data as T;
}
