import type { SitePolicy, Strictness } from "@/lib/types";

/** The detection-rules form: what an administrator is editing, before it is saved. */

/** Most trouser descriptions a uniform may list (the API's limit). */
export const MAX_BOTTOMS = 6;
/** Plain English words, as the recogniser reads the uniform description in English. */
const WORDS = /^[A-Za-z][A-Za-z '-]*$/;

export type Draft = {
  uniformEnabled: boolean;
  top: string;
  bottoms: string[];
  strictness: Strictness;
  threshold: number;
  mixingEnabled: boolean;
  seconds: string;
};

/** "  White   Shirt " → "white shirt", as the server stores it. */
export function cleanWords(text: string): string {
  return text.trim().split(/\s+/).join(" ").toLowerCase();
}

export function validWords(text: string): boolean {
  const clean = cleanWords(text);
  return clean.length >= 2 && clean.length <= 80 && WORDS.test(clean);
}

export function draftOf(policy: SitePolicy): Draft {
  return {
    uniformEnabled: policy.uniform_enabled,
    top: policy.uniform_top,
    bottoms: policy.uniform_bottoms,
    strictness: policy.uniform_strictness,
    threshold: policy.uniform_threshold,
    mixingEnabled: policy.mixing_enabled,
    seconds: String(policy.mixing_min_seconds),
  };
}

/** The uniform wording and strictness of a draft, as the API takes them. */
export function wordingBody(draft: Draft): Record<string, unknown> {
  return {
    uniform_top: cleanWords(draft.top),
    uniform_bottoms: draft.bottoms.map(cleanWords),
    ...(draft.strictness === "custom"
      ? { uniform_threshold: draft.threshold }
      : { uniform_strictness: draft.strictness }),
  };
}

export function sameDraft(a: Draft, b: Draft): boolean {
  return JSON.stringify(normalised(a)) === JSON.stringify(normalised(b));
}

function normalised(draft: Draft) {
  return { ...draft, top: cleanWords(draft.top), bottoms: draft.bottoms.map(cleanWords), seconds: Number(draft.seconds) };
}
