"use client";

import { Fragment, type ReactNode, createElement, useEffect, useMemo, useSyncExternalStore } from "react";

import {
  DEFAULT_LOCALE,
  type Direction,
  LOCALE_INFO,
  LOCALE_STORAGE_KEY,
  type Locale,
  isLocale,
} from "./config";
import type { Plural } from "./define";
import { MESSAGES, type MessageKeys } from "./messages";

export { LOCALES, LOCALE_INFO, type Locale, isLocale } from "./config";
export type { MessageKeys } from "./messages";

/** Values for `{placeholders}`; numbers are formatted for the language. */
export type MessageValues = Record<string, string | number>;
export type Translate = (key: MessageKeys, values?: MessageValues) => string;
/** Like `Translate`, but placeholders may be filled with elements (bold names, links). */
export type TranslateRich = (key: MessageKeys, values: Record<string, ReactNode>) => ReactNode;

const CHANGE_EVENT = "unishield-locale-change";

// ------------------------------------------------------------------ the current language
/**
 * The language on screen. `<html lang>` is the single source of truth in the browser:
 * the inline script sets it before the first paint and `setLocale` updates it.
 */
export function getLocale(): Locale {
  if (typeof document === "undefined") return DEFAULT_LOCALE;
  const lang = document.documentElement.lang;
  return isLocale(lang) ? lang : DEFAULT_LOCALE;
}

function apply(locale: Locale): void {
  const root = document.documentElement;
  root.lang = locale;
  root.dir = LOCALE_INFO[locale].dir;
}

/** Switches the interface language and remembers it in this browser. */
export function setLocale(locale: Locale): void {
  try {
    localStorage.setItem(LOCALE_STORAGE_KEY, locale);
  } catch {
    // Private mode: the choice still applies to this page.
  }
  if (getLocale() === locale) return;
  apply(locale);
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

function subscribe(onChange: () => void): () => void {
  const onStorage = (event: StorageEvent) => {
    // Another tab switched language: follow it.
    if (event.key === LOCALE_STORAGE_KEY && isLocale(event.newValue) && event.newValue !== getLocale()) {
      apply(event.newValue);
      onChange();
    }
  };
  window.addEventListener(CHANGE_EVENT, onChange);
  window.addEventListener("storage", onStorage);
  return () => {
    window.removeEventListener(CHANGE_EVENT, onChange);
    window.removeEventListener("storage", onStorage);
  };
}

/** The current language; components using it re-render when it changes. */
export function useLocale(): Locale {
  return useSyncExternalStore(subscribe, getLocale, () => DEFAULT_LOCALE);
}

// ------------------------------------------------------------------ formatting locales
const intlCache = new Map<Locale, string>();

/**
 * The BCP 47 locale for `Intl` formatting. Urdu uses Pakistani conventions; English
 * follows the browser's English variant (en-US, en-GB, en-PK…), defaulting to en-GB.
 */
export function intlLocale(locale: Locale = getLocale()): string {
  const cached = intlCache.get(locale);
  if (cached) return cached;
  let resolved = "ur-PK";
  if (locale === "en") {
    const languages = typeof navigator === "undefined" ? [] : navigator.languages ?? [navigator.language];
    resolved = languages.find((tag) => tag?.toLowerCase().startsWith("en")) ?? "en-GB";
  }
  intlCache.set(locale, resolved);
  return resolved;
}

// ------------------------------------------------------------------ translation
function lookup(locale: Locale, key: string): string | Plural | undefined {
  let node: unknown = MESSAGES[locale];
  for (const part of key.split(".")) {
    if (node === null || typeof node !== "object") return undefined;
    node = (node as Record<string, unknown>)[part];
  }
  if (typeof node === "string") return node;
  if (node && typeof node === "object" && "other" in node) return node as Plural;
  return undefined;
}

function formatValue(value: string | number, locale: Locale): string {
  return typeof value === "number" ? new Intl.NumberFormat(intlLocale(locale)).format(value) : value;
}

/** The message for `key` in `locale`, with `{placeholders}` filled in. */
export function translate(locale: Locale, key: MessageKeys, values?: MessageValues): string {
  let entry = lookup(locale, key) ?? lookup(DEFAULT_LOCALE, key) ?? key;
  if (typeof entry === "object") {
    const count = Number(values?.count ?? 0);
    const rule = new Intl.PluralRules(intlLocale(locale)).select(count);
    entry = rule === "one" && entry.one !== undefined ? entry.one : entry.other;
  }
  if (!values) return entry;
  return entry.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in values ? formatValue(values[name], locale) : match,
  );
}

/** Translation outside React (event handlers, error messages), in the current language. */
export function tNow(key: MessageKeys, values?: MessageValues): string {
  return translate(getLocale(), key, values);
}

/**
 * `key` in `locale` with element placeholders, e.g. `rich("users.confirmDeactivate",
 * { name: <strong>{user.name}</strong> })`. The whole sentence stays one message, so
 * each language can put the name where its grammar needs it.
 */
export function translateRich(locale: Locale, key: MessageKeys, values: Record<string, ReactNode>): ReactNode {
  const plain: MessageValues = {};
  for (const [name, value] of Object.entries(values)) {
    if (typeof value === "string" || typeof value === "number") plain[name] = value;
  }
  const text = translate(locale, key, plain);
  const parts = text.split(/\{(\w+)\}/);
  return parts.map((part, index) =>
    index % 2 === 0 ? part : createElement(Fragment, { key: index }, part in values ? values[part] : `{${part}}`),
  );
}

export type I18n = { locale: Locale; dir: Direction; t: Translate; rich: TranslateRich };

/** The current language and a `t` bound to it. */
export function useI18n(): I18n {
  const locale = useLocale();
  return useMemo(
    () => ({
      locale,
      dir: LOCALE_INFO[locale].dir,
      t: (key: MessageKeys, values?: MessageValues) => translate(locale, key, values),
      rich: (key: MessageKeys, values: Record<string, ReactNode>) => translateRich(locale, key, values),
    }),
    [locale],
  );
}

/** Shorthand for `useI18n().t`. */
export function useT(): Translate {
  return useI18n().t;
}

/**
 * Reveals the page once it is rendered in the right language (see `LOCALE_INIT_SCRIPT`).
 * Render once, near the root.
 */
export function useRevealTranslatedPage(): void {
  const locale = useLocale();
  useEffect(() => {
    if (locale === getLocale()) document.documentElement.removeAttribute("data-locale-pending");
  }, [locale]);
}

/**
 * Keeps the browser-tab title in the interface language. Page titles are declared in
 * English in each route's `metadata` (Next.js sets them on navigation); in Urdu this
 * replaces them with `"<title> · UniShield 360"`, and puts them back if Next.js
 * rewrites the title afterwards.
 */
export function useTranslatedTitle(title: string): void {
  const locale = useLocale();
  useEffect(() => {
    if (locale === DEFAULT_LOCALE) return;
    const wanted = `${title} · UniShield 360`;
    const apply = () => {
      if (document.title !== wanted) document.title = wanted;
    };
    apply();
    const observer = new MutationObserver(apply);
    observer.observe(document.head, { subtree: true, childList: true, characterData: true });
    return () => observer.disconnect();
  }, [locale, title]);
}
