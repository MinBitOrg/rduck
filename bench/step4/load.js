// Load for the step 4 test code, run by k6. `bench/step4_run.py` starts it and judges the result.
//
// Everything is sent on a fixed schedule. If the server stalls, the schedule goes on, so the
// waiting time shows up in the results. The rates first rise for a few seconds, because a thousand
// new TLS connections in the first second say nothing about normal use. Those seconds must work
// without errors, but their times don't count.

import exec from "k6/execution";
import http from "k6/http";
import { Counter, Rate, Trend } from "k6/metrics";

const { URL, SESSION } = __ENV;
const SECONDS = Number(__ENV.SECONDS);
const WARM_UP = Number(__ENV.WARM_UP);
const WINDOW = Number(__ENV.WINDOW);
const FIRST_WRITE = Number(__ENV.FIRST_WRITE);
const RATES = JSON.parse(__ENV.RATES); // requests per second of each kind
const STORES = 200;
const CATEGORIES = 30;
const CELLS = STORES * CATEGORIES * 36;

const times = {};
for (const kind of ["write", "row", "grid", "dashboard"]) times[kind] = new Trend(`${kind}_ms`, true);
const accepted = new Counter("accepted");
const stale = new Counter("stale");
const failed = new Counter("failed");
const cacheHit = new Rate("cache_hit");

function scenario(kind) {
  const rate = RATES[kind];
  return {
    executor: "ramping-arrival-rate",
    exec: kind,
    startRate: 0,
    timeUnit: "10s",
    stages: [
      { target: Math.round(rate * 10), duration: `${WARM_UP}s` },
      { target: Math.round(rate * 10), duration: `${SECONDS}s` },
    ],
    // Enough for a stall of about a second. Starting more virtual users costs the generator time.
    preAllocatedVUs: Math.max(20, Math.ceil(rate)),
    maxVUs: Math.max(100, Math.ceil(rate * 3)),
  };
}

// k6 reports a time window only when a limit names it. These limits always hold.
const thresholds = {};
for (const kind of ["write", "grid", "dashboard"]) {
  for (let start = 0; RATES[kind] && start < SECONDS; start += WINDOW) {
    thresholds[`${kind}_ms{window:${start / WINDOW}}`] = ["max>=0"];
  }
}

export const options = {
  scenarios: Object.fromEntries(
    Object.keys(RATES).filter((kind) => RATES[kind]).map((kind) => [kind, scenario(kind)]),
  ),
  thresholds,
  summaryTrendStats: ["count", "med", "p(95)", "p(99)", "max"],
  systemTags: ["status"],
  discardResponseBodies: true,
};

export function setup() {
  return { started: Date.now() };
}

function send(data, kind, method, path, body, headers) {
  const elapsed = (Date.now() - data.started) / 1000 - WARM_UP;
  const window = Math.min(Math.floor(elapsed / WINDOW), Math.ceil(SECONDS / WINDOW) - 1);
  const response = http.request(method, `${URL}${path}`, body, {
    headers: { Cookie: `session=${SESSION}`, ...headers },
  });
  if (response.status === 200 && elapsed >= 0) {
    times[kind].add(response.timings.duration, { window: `${window}` });
  }
  return response;
}

const any = (below) => Math.floor(Math.random() * below);

function cell(n) {
  const year = 2024 + Math.floor(n / (STORES * CATEGORIES) / 12);
  const month = (Math.floor(n / (STORES * CATEGORIES)) % 12) + 1;
  const day = `${year}-${String(month).padStart(2, "0")}-01`;
  return `/targets/${n % STORES}/${Math.floor(n / STORES) % CATEGORIES}/${day}`;
}

export function write(data) {
  // Walks over all cells in a fixed order, so the version of each one is known beforehand.
  const n = FIRST_WRITE + exec.scenario.iterationInTest;
  const path = cell((n * 7919) % CELLS);
  let version = `"${Math.floor(n / CELLS) + 1}"`;
  for (let attempt = 0; attempt < 2; attempt++) {
    const response = send(data, "write", "PUT", path, JSON.stringify({ amount: any(100000) }), {
      "Content-Type": "application/json",
      "If-Match": version,
      "Idempotency-Key": crypto.randomUUID(),
    });
    if (response.status === 200) {
      accepted.add(1);
      return;
    }
    if (response.status !== 412) break;
    stale.add(1); // an earlier run was cut short
    version = response.headers["Etag"];
  }
  failed.add(1);
}

function read(data, kind, path) {
  const response = send(data, kind, "GET", path, null, {});
  if (response.status !== 200) failed.add(1);
  return response;
}

export function row(data) {
  read(data, "row", cell(any(CELLS)));
}

export function grid(data) {
  read(data, "grid", `/grid/${any(STORES)}/${2024 + any(3)}`);
}

export function dashboard(data) {
  const kind = any(4) === 0 ? "all" : "store";
  const response = read(data, "dashboard", `/dashboard/${kind}/${any(STORES)}`);
  cacheHit.add(response.headers["X-Cache"] === "hit" ? 1 : 0);
}
