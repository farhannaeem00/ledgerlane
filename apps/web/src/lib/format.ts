/** Money arrives from the API as whole cents. */
export function formatMoney(
  cents: number,
  currency: string,
  decimals = 0,
): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(cents / 100);
}

export function formatMoneyCompact(cents: number, currency: string): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(cents / 100);
}

/** "2026-12-09" as a date at local midnight. */
function parseIsoDay(day: string): Date {
  const [year, month, date] = day.split("-").map(Number);
  return new Date(year, month - 1, date);
}

/** "2026-12-09" becomes "Dec 9". */
export function formatShortDate(day: string): string {
  return parseIsoDay(day).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
}

/** "2026-12-09" becomes "Dec 9, 2026". */
export function formatDate(day: string): string {
  return parseIsoDay(day).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

/** Today in the browser's time zone, as "YYYY-MM-DD". */
export function localTodayIso(): string {
  const now = new Date();
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/** Whole days from one "YYYY-MM-DD" day to another. */
export function daysBetween(fromDay: string, toDay: string): number {
  const milliseconds = parseIsoDay(toDay).getTime() - parseIsoDay(fromDay).getTime();
  return Math.round(milliseconds / 86_400_000);
}