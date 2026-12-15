/**
 * Display helpers. Everything here runs in the browser, in the interface language
 * (English or Urdu) and the user's time zone. Components that call them must
 * re-render when the language changes, which `useI18n()` takes care of.
 */
import { type MessageKeys, getLocale, intlLocale, tNow } from "@/i18n";

const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["year", 365 * 24 * 3600],
  ["month", 30 * 24 * 3600],
  ["week", 7 * 24 * 3600],
  ["day", 24 * 3600],
  ["hour", 3600],
  ["minute", 60],
];

const relativeFormats = new Map<string, Intl.RelativeTimeFormat>();

function relativeFormat(): Intl.RelativeTimeFormat {
  const locale = intlLocale();
  let format = relativeFormats.get(locale);
  if (!format) {
    format = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
    relativeFormats.set(locale, format);
  }
  return format;
}

/** "3 minutes ago", "yesterday", "just now" (or the Urdu equivalent). */
export function timeAgo(value: string | Date, now: number = Date.now()): string {
  const seconds = Math.round((new Date(value).getTime() - now) / 1000);
  for (const [unit, size] of UNITS) {
    if (Math.abs(seconds) >= size) return relativeFormat().format(Math.round(seconds / size), unit);
  }
  return tNow("common.time.justNow");
}

export function formatDateTime(value: string | Date): string {
  return new Date(value).toLocaleString(intlLocale(), {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function formatTime(value: string | Date): string {
  return new Date(value).toLocaleTimeString(intlLocale(), { hour: "2-digit", minute: "2-digit" });
}

/** A calendar date ("2026-03-02") shown without any time-zone shift. */
export function formatDay(
  isoDate: string,
  options: Intl.DateTimeFormatOptions = { weekday: "short", month: "short", day: "numeric" },
): string {
  const [year, month, day] = isoDate.slice(0, 10).split("-").map(Number);
  return new Date(year, month - 1, day).toLocaleDateString(intlLocale(), options);
}

/** "09:00" from "09:00:00". */
export function shortTime(value: string): string {
  return value.slice(0, 5);
}

/** A number in the interface language, e.g. 1,250. */
export function formatNumber(value: number, options?: Intl.NumberFormatOptions): string {
  return new Intl.NumberFormat(intlLocale(), options).format(value);
}

export function formatPercent(value: number, digits = 1): string {
  return `${formatNumber(value, { minimumFractionDigits: digits, maximumFractionDigits: digits })}%`;
}

/** Start of today in the user's time zone, as an ISO timestamp with its offset. */
export function startOfTodayIso(): string {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), now.getDate()).toISOString();
}

/** The message key of a greeting for the time of day. */
export function greetingKey(date: Date = new Date()): MessageKeys {
  const hour = date.getHours();
  if (hour < 12) return "common.time.greeting.morning";
  if (hour < 18) return "common.time.greeting.afternoon";
  return "common.time.greeting.evening";
}

export function firstName(name: string): string {
  return name.replace(/^(Dr|Prof|Mr|Ms|Mrs)\.?\s+/i, "").split(/\s+/)[0] ?? name;
}

/** Whether the interface is right to left (Urdu). */
export function isRtl(): boolean {
  return getLocale() === "ur";
}
