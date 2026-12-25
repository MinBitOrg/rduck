import { expect, test } from "vitest";

import type { Cell } from "./api/client";
import { newest } from "./TargetsPage";

const cell = (version: number, amount: string): Cell => ({
  category_id: 1,
  month: "2026-01-01",
  amount,
  version,
  actual: null,
});

test("a late answer does not put an older version back", () => {
  expect(newest([cell(3, "30")], [cell(2, "20")])).toEqual([cell(3, "30")]);
  expect(newest([cell(3, "30")], [cell(4, "40")])).toEqual([cell(4, "40")]);
  expect(newest(undefined, [cell(1, "10")])).toEqual([cell(1, "10")]);
});
