import { afterEach, expect, test, vi } from "vitest";

import { type Change, saveTarget } from "./save";

const change: Change = {
  storeId: 1,
  categoryId: 2,
  month: "2026-01-01",
  amount: "5",
  version: 3,
  key: "the-key-of-this-change",
};
const target = { amount: "5.00", version: 4, changed_by: null, changed_at: "2026-01-01T00:00:00Z" };

function answer(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** Plays these answers in order, and returns the requests that were sent. */
function server(...answers: (Response | Error)[]): Request[] {
  const requests: Request[] = [];
  vi.stubGlobal("fetch", (request: Request) => {
    requests.push(request);
    const next = answers.shift();
    return next instanceof Response ? Promise.resolve(next) : Promise.reject(next ?? new Error());
  });
  return requests;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("repeats a dropped request with the same key", async () => {
  const requests = server(new TypeError("offline"), answer(503, {}), answer(200, target));
  const result = await saveTarget(change, 1);
  expect(result).toEqual({ kind: "saved", target });
  expect(requests.map((r) => r.headers.get("idempotency-key"))).toEqual(Array(3).fill(change.key));
  expect(requests[0]?.headers.get("if-match")).toBe('"3"');
});

test("returns the value that won", async () => {
  server(answer(412, { detail: "", conflict_id: 1, current: target }));
  expect(await saveTarget(change, 1)).toEqual({ kind: "conflict", current: target });
});

test("does not repeat a refused request", async () => {
  const requests = server(answer(403, { detail: "Not your store" }));
  await expect(saveTarget(change, 1)).rejects.toThrow("Not your store");
  expect(requests).toHaveLength(1);
});

test("gives up in the end and says what is unknown", async () => {
  const requests = server();
  vi.stubGlobal("fetch", (request: Request) => {
    requests.push(request);
    return Promise.reject(new TypeError("offline"));
  });
  await expect(saveTarget(change, 1)).rejects.toThrow("We don't know if your change was saved");
  expect(requests).toHaveLength(5);
});
