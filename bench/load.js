// Load for the example app, run by k6. `bench/run.py` starts it and judges the result.
//
// LOAD=conflict  VUS writers save the same few cells as fast as they can (gate P-3).
// LOAD=writes    RATE writes per second on different cells (S-2).
// LOAD=users     USERS people who each do something every 10 seconds (S-1).
//
// `writes` and `users` send on a fixed schedule. If the server stalls, the schedule goes on, so
// the waiting time shows up in the results.

import exec from "k6/execution";
import { SharedArray } from "k6/data";
import http from "k6/http";
import { Counter, Trend } from "k6/metrics";

const { LOAD, URL, PASSWORD, TRAFFIC } = __ENV;
const SECONDS = Number(__ENV.SECONDS);
// Shared, because thousands of virtual users with a copy each need more memory than the machine has.
const EDITS = new SharedArray("edits", () =>
  open(TRAFFIC).trim().split("\n").map((line) => JSON.parse(line)),
);

const accepted = new Counter("accepted");
const refused = new Counter("refused");
const failed = new Counter("failed");
const writeTime = new Trend("accepted_write_ms", true);
const gridTime = new Trend("grid_ms", true);
const readTime = new Trend("row_read_ms", true);

function fixedSchedule(perSecond) {
  return {
    executor: "constant-arrival-rate",
    rate: Math.round(perSecond * 10),
    timeUnit: "10s",
    duration: `${SECONDS}s`,
    preAllocatedVUs: Math.max(20, Math.round(perSecond / 2)),
    maxVUs: Math.max(100, Math.round(perSecond * 2)),
  };
}

const SCENARIOS = {
  conflict: () => ({ executor: "constant-vus", vus: Number(__ENV.VUS), duration: `${SECONDS}s` }),
  writes: () => fixedSchedule(Number(__ENV.RATE)),
  users: () => fixedSchedule(Number(__ENV.USERS) / 10),
};

export const options = {
  scenarios: { load: { ...SCENARIOS[LOAD](), exec: LOAD } },
  summaryTrendStats: ["count", "med", "p(95)", "p(99)", "max"],
  discardResponseBodies: false,
};

export function setup() {
  // An admin may edit every store, so the writes can spread over all of them.
  const body = JSON.stringify({ email: "anna@example.com", password: PASSWORD });
  const response = http.post(`${URL}/api/auth/login`, body, {
    headers: { "Content-Type": "application/json" },
  });
  if (response.status !== 200) throw new Error(`Login failed with ${response.status}`);
  return { cookie: response.cookies.rduck_session[0].value };
}

// Each virtual user remembers the version of the cells it has seen, as a browser does.
const versions = {};

function headers(data, more) {
  return { Cookie: `rduck_session=${data.cookie}`, ...more };
}

function get(data, path, trend, name) {
  const response = http.get(`${URL}${path}`, { headers: headers(data), tags: { name } });
  if (response.status === 200) trend.add(response.timings.duration);
  else failed.add(1);
  return response;
}

function save(data, edit) {
  const path = `/api/targets/${edit.store_id}/${edit.category_id}/${edit.month}`;
  if (versions[path] === undefined) {
    versions[path] = get(data, path, readTime, "row").json("version");
  }
  // A planned conflict sends a version that can't be current.
  const version = edit.stale ? versions[path] + 1000000 : versions[path];
  const response = http.put(`${URL}${path}`, JSON.stringify({ amount: edit.amount }), {
    headers: headers(data, {
      "Content-Type": "application/json",
      "If-Match": `"${version}"`,
      "Idempotency-Key": `${__ENV.RUN}-${exec.vu.idInTest}-${exec.vu.iterationInScenario}`,
    }),
    tags: { name: "save" },
  });
  // The checker compares these ids with what the database stored.
  if (response.status === 200) {
    accepted.add(1);
    writeTime.add(response.timings.duration);
    versions[path] = response.json("version");
    console.log(`saved ${response.json("history_id")}`);
  } else if (response.status === 412) {
    refused.add(1);
    versions[path] = response.json("current.version");
    console.log(`refused ${response.json("conflict_id")}`);
  } else {
    failed.add(1);
  }
}

export function conflict(data) {
  // Generated edits, dealt out like cards, so that no two writers send the same one.
  const n = (exec.vu.idInTest - 1 + exec.vu.iterationInScenario * Number(__ENV.VUS)) % EDITS.length;
  save(data, EDITS[n]);
}

export function writes(data) {
  save(data, EDITS[exec.scenario.iterationInTest % EDITS.length]);
}

export function users(data) {
  // Out of ten actions: six look at a store, two open a cell's history, two change a target.
  const n = exec.scenario.iterationInTest;
  const edit = EDITS[n % EDITS.length];
  if (n % 10 < 6) {
    get(data, `/api/targets?store_id=${edit.store_id}&year=2026`, gridTime, "grid");
  } else if (n % 10 < 8) {
    const path = `/api/targets/${edit.store_id}/${edit.category_id}/${edit.month}/history`;
    get(data, path, readTime, "history");
  } else {
    save(data, edit);
  }
}
