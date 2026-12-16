import { type Translate, tNow } from "@/i18n";
import { formatNumber } from "@/lib/format";
import type { EventPerson, Violation } from "@/lib/types";

const oneDecimal = { minimumFractionDigits: 1, maximumFractionDigits: 1 };

/** "#12" as an isolated left-to-right run, so it reads "#12" inside Urdu text too. */
export function trackNumber(track: number): string {
  return `\u2066#${formatNumber(track)}\u2069`;
}

function trackOf(event: Violation, role: EventPerson["role"]): string {
  const person = event.facts?.people.find((p) => p.role === role);
  return person ? trackNumber(person.track) : "?";
}

/**
 * One sentence saying what an event is, in the interface language. Newer events carry
 * their facts as data; older ones only have the English sentence the server stored.
 */
export function describeEvent(event: Violation, t: Translate = tNow): string | null {
  const facts = event.facts;
  if (facts?.rule === "mixing" && facts.distance_m !== null && facts.seconds !== null) {
    return t(facts.together ? "review.event.mixingTogether" : "review.event.mixing", {
      man: trackOf(event, "man"),
      woman: trackOf(event, "woman"),
      distance: formatNumber(facts.distance_m, oneDecimal),
      seconds: formatNumber(Math.round(facts.seconds)),
    });
  }
  if (facts?.rule === "uniform") return t("review.event.uniform", { track: trackOf(event, "man") });
  return event.details;
}

/** "Man #3" / "Woman #4", in the interface language. */
export function personLabel(person: EventPerson, t: Translate = tNow): string {
  return t(`review.event.${person.role}`, { track: trackNumber(person.track) });
}
