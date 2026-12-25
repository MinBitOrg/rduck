import { api, failure, type Target } from "./api/client";

export type SaveResult =
  | { kind: "saved"; target: Target }
  /** Someone else saved first. Nothing was changed. */
  | { kind: "conflict"; current: Target };

export interface Change {
  storeId: number;
  categoryId: number;
  month: string;
  amount: string;
  /** The version the user was looking at when they started to edit. */
  version: number;
  /** Names this change. Repeats of the same change use the same key, a new change a new one. */
  key: string;
}

const ATTEMPTS = 5;
const TIMEOUT_MS = 10_000;

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Saves one target. If the connection drops, we cannot know whether the server got the change,
 * so we send it again with the same idempotency key. The server applies it only once.
 */
export async function saveTarget(change: Change, pause = 500): Promise<SaveResult> {
  for (let attempt = 1; ; attempt++) {
    try {
      const result = await send(change);
      if (result) return result;
    } catch (error) {
      // fetch throws a TypeError without a network, and a DOMException after the timeout.
      const dropped = error instanceof TypeError || error instanceof DOMException;
      if (!dropped) throw error;
    }
    if (attempt === ATTEMPTS) {
      throw new Error("The server can't be reached. We don't know if your change was saved.");
    }
    await wait(pause * 2 ** (attempt - 1));
  }
}

/** Returns undefined if the server is briefly unavailable and the request can be repeated. */
async function send(change: Change): Promise<SaveResult | undefined> {
  const { data, error, response } = await api.PUT(
    "/api/targets/{store_id}/{category_id}/{month}",
    {
      params: {
        path: { store_id: change.storeId, category_id: change.categoryId, month: change.month },
        header: { "if-match": `"${change.version}"`, "idempotency-key": change.key },
      },
      body: { amount: change.amount },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    },
  );
  if (data) return { kind: "saved", target: data };
  if (response.status === 412 && error && "current" in error) {
    return { kind: "conflict", current: error.current };
  }
  if ([502, 503, 504].includes(response.status)) return undefined;
  throw failure(response, error);
}
