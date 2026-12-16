"use client";

import { Archive, Film, HardDrive, Repeat } from "lucide-react";

import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Callout } from "@/components/ui/feedback";
import { Field } from "@/components/ui/form";
import { Toggle } from "@/components/ui/toggle";
import { useI18n } from "@/i18n";
import { formatNumber, timeAgo } from "@/lib/format";
import type { EvidenceStatus } from "@/lib/types";

import type { Draft } from "./draft";
import { UnitInput } from "./UnitInput";

/** Limits of the evidence settings (the API's). */
export const EVIDENCE_LIMITS = {
  mergeMinutes: [0, 60],
  retentionDays: [1, 3650],
  dismissedDays: [0, 3650],
} as const;

/** "1.2 GB", "350 MB" in the interface language. */
function formatSize(bytes: number): string {
  const gigabytes = bytes / 1024 ** 3;
  if (gigabytes >= 1) {
    return formatNumber(gigabytes, { style: "unit", unit: "gigabyte", maximumFractionDigits: 1 });
  }
  return formatNumber(bytes / 1024 ** 2, { style: "unit", unit: "megabyte", maximumFractionDigits: 0 });
}

/** Clips, merging repeats and how long evidence is kept, with the disk space it takes. */
export function EvidenceSettings({
  draft,
  invalid,
  evidence,
  onChange,
}: {
  draft: Draft;
  invalid: Partial<Record<"mergeMinutes" | "retentionDays" | "dismissedDays", boolean>>;
  evidence: EvidenceStatus;
  onChange: <K extends keyof Draft>(key: K, value: Draft[K]) => void;
}) {
  const { t } = useI18n();
  const range = (key: keyof typeof EVIDENCE_LIMITS) =>
    t("policy.evidence.range", {
      min: formatNumber(EVIDENCE_LIMITS[key][0]),
      max: formatNumber(EVIDENCE_LIMITS[key][1]),
    });

  return (
    <Card>
      <CardHeader title={t("policy.evidence.title")} icon={<Archive />} description={t("policy.evidence.description")} />
      <CardBody className="flex flex-col gap-5">
        <Toggle
          icon={<Film className="size-4 text-primary" aria-hidden="true" />}
          label={t("policy.evidence.clips")}
          hint={t("policy.evidence.clipsHint")}
          checked={draft.clipsEnabled}
          disabled={!evidence.clips_available}
          onChange={(value) => onChange("clipsEnabled", value)}
        />
        {!evidence.clips_available && <Callout tone="info">{t("policy.evidence.noEncoder")}</Callout>}
        {evidence.clips_available && evidence.clips_paused && draft.clipsEnabled && (
          <Callout tone="warning">{t("policy.evidence.paused")}</Callout>
        )}

        <Field
          label={t("policy.evidence.merge")}
          hint={t("policy.evidence.mergeHint")}
          error={invalid.mergeMinutes ? range("mergeMinutes") : null}
        >
          <UnitInput
            unit={t("policy.evidence.minutes")}
            required
            min={EVIDENCE_LIMITS.mergeMinutes[0]}
            max={EVIDENCE_LIMITS.mergeMinutes[1]}
            step={1}
            value={draft.mergeMinutes}
            onChange={(e) => onChange("mergeMinutes", e.target.value)}
          />
        </Field>

        <div className="grid gap-5 sm:grid-cols-2">
          <Field
            label={t("policy.evidence.retention")}
            hint={t("policy.evidence.retentionHint")}
            error={invalid.retentionDays ? range("retentionDays") : null}
          >
            <UnitInput
              unit={t("policy.evidence.days")}
              required
              min={EVIDENCE_LIMITS.retentionDays[0]}
              max={EVIDENCE_LIMITS.retentionDays[1]}
              step={1}
              value={draft.retentionDays}
              onChange={(e) => onChange("retentionDays", e.target.value)}
            />
          </Field>
          <Field
            label={t("policy.evidence.dismissed")}
            hint={t("policy.evidence.dismissedHint")}
            error={invalid.dismissedDays ? range("dismissedDays") : null}
          >
            <UnitInput
              unit={t("policy.evidence.days")}
              required
              min={EVIDENCE_LIMITS.dismissedDays[0]}
              max={EVIDENCE_LIMITS.dismissedDays[1]}
              step={1}
              value={draft.dismissedDays}
              onChange={(e) => onChange("dismissedDays", e.target.value)}
            />
          </Field>
        </div>

        <div className="flex flex-col gap-1.5 border-t border-border pt-4 text-xs text-muted-foreground">
          <p className="flex items-center gap-2">
            <HardDrive className="size-3.5 shrink-0" aria-hidden="true" />
            {evidence.free_bytes !== null
              ? t("policy.evidence.usage", {
                  size: formatSize(evidence.bytes),
                  files: formatNumber(evidence.files),
                  free: formatSize(evidence.free_bytes),
                })
              : t("policy.evidence.usageNoDisk", {
                  size: formatSize(evidence.bytes),
                  files: formatNumber(evidence.files),
                })}
          </p>
          <p className="flex items-center gap-2">
            <Repeat className="size-3.5 shrink-0" aria-hidden="true" />
            {!evidence.last_cleanup_at
              ? t("policy.evidence.noCleanup")
              : evidence.last_cleanup_events === 0
                ? t("policy.evidence.lastCleanupNone", { when: timeAgo(evidence.last_cleanup_at) })
                : t("policy.evidence.lastCleanup", {
                    when: timeAgo(evidence.last_cleanup_at),
                    count: evidence.last_cleanup_events,
                  })}
          </p>
        </div>
      </CardBody>
    </Card>
  );
}
