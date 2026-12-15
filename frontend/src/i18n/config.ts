/**
 * The interface languages. UniShield 360 supports exactly two: English, the default
 * for international customers, and Urdu (right to left) for institutions in Pakistan.
 */
export const LOCALES = ["en", "ur"] as const;
export type Locale = (typeof LOCALES)[number];

export const DEFAULT_LOCALE: Locale = "en";
export const LOCALE_STORAGE_KEY = "unishield-locale";
/**
 * Session flag: the language on screen was chosen before signing in (on the sign-in
 * page, or from the browser's preferences), so it wins over the account's at sign-in.
 */
export const LOCALE_CHOSEN_KEY = "unishield-locale-chosen";

export type Direction = "ltr" | "rtl";

export const LOCALE_INFO: Record<Locale, { name: string; englishName: string; dir: Direction }> = {
  en: { name: "English", englishName: "English", dir: "ltr" },
  ur: { name: "اردو", englishName: "Urdu", dir: "rtl" },
};

export function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && (LOCALES as readonly string[]).includes(value);
}
