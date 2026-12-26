import { expect, test } from "vitest";

import { difference, editableAmount, formatAmount, parseAmount } from "./money";

test.each([
  ["1250", "en", "1250"],
  ["1,250.5", "en", "1250.5"],
  ["€ 1,234,567.89", "en", "1234567.89"],
  ["1.250,50", "nl", "1250.50"],
  ["1 250,50", "fr", "1250.50"],
  ["007", "en", "7"],
  ["0", "en", "0"],
])("reads %s in %s", (input, locale, amount) => {
  expect(parseAmount(input, locale)).toBe(amount);
});

test.each([
  ["1,5", "en"], // would become 15 if separators were just dropped
  ["1.250", "en"],
  ["1.5", "nl"],
  ["12,34,567", "en"],
  ["-5", "en"],
  ["1e5", "en"],
  ["", "en"],
  ["ten", "en"],
  ["1234567890123", "en"],
])("refuses %s in %s", (input, locale) => {
  expect(parseAmount(input, locale)).toBeNull();
});

test.each(["en", "nl", "fr", "de"])("editing an amount in %s keeps its value", (locale) => {
  expect(parseAmount(editableAmount("1250.50", locale), locale)).toBe("1250.50");
  expect(parseAmount(formatAmount("999999999999.99", locale), locale)).toBe("999999999999.99");
});

test("shows cents only when there are any", () => {
  expect(formatAmount("1250.00", "en")).toBe("1,250");
  expect(formatAmount("1250.50", "en")).toBe("1,250.50");
});

test("compares actual sales with the target", () => {
  expect(difference("1000", "1040.00", "en")).toBe("+4%");
  expect(difference("1000", "900", "en")).toBe("-10%");
  expect(difference("1000", null, "en")).toBe("");
  expect(difference("0", "900", "en")).toBe("");
});
