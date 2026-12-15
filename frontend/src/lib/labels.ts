import type { BadgeTone } from "@/components/ui/badge";
import type { Eligibility, ViolationStatus, ViolationType } from "@/lib/types";

export const EVENT_TYPE: Record<ViolationType, { label: string; short: string; tone: BadgeTone }> = {
  proximity: { label: "Gender mixing", short: "Mixing", tone: "mixing" },
  uniform: { label: "Uniform policy", short: "Uniform", tone: "uniform" },
};

export const EVENT_STATUS: Record<ViolationStatus, { label: string; tone: BadgeTone }> = {
  pending: { label: "Awaiting review", tone: "warning" },
  confirmed: { label: "Confirmed", tone: "danger" },
  dismissed: { label: "Dismissed", tone: "neutral" },
};

export const ELIGIBILITY: Record<Eligibility, { tone: BadgeTone; text: string; bar: string }> = {
  Eligible: { tone: "success", text: "text-success", bar: "bg-success" },
  "At Risk": { tone: "warning", text: "text-warning", bar: "bg-warning" },
  "Not Eligible": { tone: "danger", text: "text-danger", bar: "bg-danger" },
};

/** Eligibility style for any label the API returns (unknown labels look neutral). */
export function eligibilityStyle(label: string) {
  return ELIGIBILITY[label as Eligibility] ?? { tone: "neutral" as const, text: "text-muted-foreground", bar: "bg-subtle-foreground" };
}

export function confidenceLabel(score: number | null): string {
  return score == null ? "—" : `${Math.round(score * 100)}%`;
}
