/**
 * Amounts travel as decimal strings such as "1250.50" and are never calculated with as floating
 * point numbers, except to show a percentage.
 */

function separators(locale?: string): { group: string; decimal: string } {
  const parts = new Intl.NumberFormat(locale, { useGrouping: true }).formatToParts(1234567.5);
  const find = (type: string) => parts.find((part) => part.type === type)?.value ?? "";
  return { group: find("group"), decimal: find("decimal") };
}

const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Turns "1,250.5" into "1250.5", or returns null if it is not clearly an amount. */
export function parseAmount(input: string, locale?: string): string | null {
  const { group, decimal } = separators(locale);
  // Some languages group with a special space. People type a normal one.
  const spaced = /\s/.test(group);
  const text = input.trim().replace(/^€\s*/, "");
  const g = spaced ? "\\s" : escape(group);
  const d = escape(decimal);
  // Separators must be where they belong. Otherwise "1,5" would silently become 15.
  const shape = new RegExp(`^(\\d+|\\d{1,3}(?:${g}\\d{3})+)(?:${d}(\\d{1,2}))?$`);
  const match = shape.exec(text);
  if (!match?.[1]) return null;
  const whole = match[1].replace(/\D/g, "").replace(/^0+(?=\d)/, "");
  if (whole.length > 12) return null;
  return match[2] ? `${whole}.${match[2]}` : whole;
}

export function formatAmount(amount: string, locale?: string): string {
  const cents = !/^-?\d+(\.0*)?$/.test(amount);
  return new Intl.NumberFormat(locale, {
    minimumFractionDigits: cents ? 2 : 0,
    maximumFractionDigits: cents ? 2 : 0,
  }).format(amount as `${number}`);
}

/** What the input shows when you start editing: the exact amount, in your own notation. */
export function editableAmount(amount: string, locale?: string): string {
  const { decimal } = separators(locale);
  return amount.replace(/\.0*$/, "").replace(".", decimal);
}

/** How far the actual is from the target, such as "+4%". Empty if there is nothing to compare. */
export function difference(target: string, actual: string | null, locale?: string): string {
  if (actual === null || Number(target) === 0) return "";
  const ratio = (Number(actual) - Number(target)) / Number(target);
  return new Intl.NumberFormat(locale, {
    style: "percent",
    maximumFractionDigits: 0,
    signDisplay: "exceptZero",
  }).format(ratio);
}
