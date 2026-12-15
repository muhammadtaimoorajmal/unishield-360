import type { BadgeTone } from "@/components/ui/badge";
import type { MessageKeys, Translate } from "@/i18n";
import { formatPercent } from "@/lib/format";
import type { Eligibility, ViolationStatus, ViolationType } from "@/lib/types";

/** Policy event types: the message keys of their names, and their colour. */
export const EVENT_TYPE: Record<ViolationType, { label: MessageKeys; short: MessageKeys; tone: BadgeTone }> = {
  proximity: { label: "labels.eventType.proximity", short: "labels.eventTypeShort.proximity", tone: "mixing" },
  uniform: { label: "labels.eventType.uniform", short: "labels.eventTypeShort.uniform", tone: "uniform" },
};

export const EVENT_STATUS: Record<ViolationStatus, { label: MessageKeys; tone: BadgeTone }> = {
  pending: { label: "labels.eventStatus.pending", tone: "warning" },
  confirmed: { label: "labels.eventStatus.confirmed", tone: "danger" },
  dismissed: { label: "labels.eventStatus.dismissed", tone: "neutral" },
};

type EligibilityStyle = { label: MessageKeys | null; tone: BadgeTone; text: string; bar: string };

export const ELIGIBILITY: Record<Eligibility, EligibilityStyle> = {
  Eligible: { label: "labels.eligibility.eligible", tone: "success", text: "text-success", bar: "bg-success" },
  "At Risk": { label: "labels.eligibility.atRisk", tone: "warning", text: "text-warning", bar: "bg-warning" },
  "Not Eligible": { label: "labels.eligibility.notEligible", tone: "danger", text: "text-danger", bar: "bg-danger" },
};

/**
 * Style and message key for an eligibility band the API returns. An unknown band looks
 * neutral and has no key: show the API's text as it is.
 */
export function eligibilityStyle(band: string): EligibilityStyle {
  return (
    ELIGIBILITY[band as Eligibility] ?? {
      label: null,
      tone: "neutral" as const,
      text: "text-muted-foreground",
      bar: "bg-subtle-foreground",
    }
  );
}

/** The instructor's name, or "Instructor not assigned". */
export function instructorLabel(t: Translate, instructor: string | null): string {
  return instructor ?? t("labels.noInstructor");
}

export function confidenceLabel(score: number | null): string {
  return score == null ? "—" : formatPercent(score * 100, 0);
}
