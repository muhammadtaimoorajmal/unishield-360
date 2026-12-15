/**
 * Message catalogues. Each namespace keeps its English and Urdu text side by side:
 *
 *     export const account = defineMessages({
 *       en: { title: "My account", devices: { one: "{count} device", other: "{count} devices" } },
 *       ur: { title: "میرا اکاؤنٹ", devices: { one: "{count} ڈیوائس", other: "{count} ڈیوائسز" } },
 *     });
 *
 * English is the source of truth. The Urdu catalogue must have exactly the same keys:
 * a missing or extra key is a type error, so an untranslated string cannot ship.
 *
 * - `{name}` placeholders are filled from the values passed to `t`.
 * - An object with `one` and `other` is a plural, chosen from the `count` value.
 */

/** A plural message: `other` is required, `one` is used when the language says so. */
export type Plural = { one?: string; other: string };

type Catalogue = { [key: string]: string | Plural | Catalogue };

/** The same keys as `T`, with any text as the values. */
export type Translation<T> = {
  [K in keyof T]: T[K] extends string ? string : T[K] extends Plural ? Plural : Translation<T[K]>;
};

export function defineMessages<T extends Catalogue>(messages: {
  en: T;
  ur: NoInfer<Translation<T>>;
}): { en: T; ur: Translation<T> } {
  return messages;
}

/** Dot-separated keys of a catalogue, for example `"devices.title"`. */
export type MessageKey<T> = {
  [K in keyof T & string]: T[K] extends string | Plural ? K : `${K}.${MessageKey<T[K]>}`;
}[keyof T & string];
