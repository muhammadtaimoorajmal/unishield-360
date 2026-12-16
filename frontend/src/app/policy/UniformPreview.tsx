"use client";

import { Cctv, Eye, RotateCw, ScanEye } from "lucide-react";
import { useId, useState } from "react";

import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button, ButtonLink } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Callout, EmptyState, Skeleton } from "@/components/ui/feedback";
import { Label, Select } from "@/components/ui/form";
import { type MessageKeys, useI18n } from "@/i18n";
import { apiJson, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { trackNumber } from "@/lib/event-text";
import { formatNumber } from "@/lib/format";
import type { Camera, PreviewPerson, UniformPreview } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

import { type Draft, wordingBody } from "./draft";

type Verdict = "inUniform" | "notInUniform" | "notJudged" | "man" | "woman" | "unsure";

const VERDICTS: Record<Verdict, { label: MessageKeys; box: string; tag: string; tone: BadgeTone }> = {
  inUniform: { label: "policy.preview.inUniform", box: "border-success", tag: "bg-success", tone: "success" },
  notInUniform: { label: "policy.preview.notInUniform", box: "border-danger", tag: "bg-danger", tone: "danger" },
  notJudged: { label: "policy.preview.notJudged", box: "border-info", tag: "bg-info", tone: "info" },
  man: { label: "policy.preview.man", box: "border-info", tag: "bg-info", tone: "info" },
  woman: { label: "policy.preview.woman", box: "border-mixing", tag: "bg-mixing", tone: "mixing" },
  unsure: { label: "policy.preview.unsure", box: "border-muted-foreground", tag: "bg-muted-foreground", tone: "neutral" },
};

function verdictOf(person: PreviewPerson): Verdict {
  if (person.gender === "woman") return "woman";
  if (person.gender === "unsure") return "unsure";
  if (person.uniform === "uniform") return "inUniform";
  if (person.uniform === "no_uniform") return "notInUniform";
  if (person.uniform === "not_judged") return "notJudged";
  return "man";
}

const signed = { signDisplay: "always", minimumFractionDigits: 3, maximumFractionDigits: 3 } as const;

/** Judge a running camera's current picture by the uniform being edited (not saved). */
export function UniformPreviewCard({ draft, wordingValid }: { draft: Draft; wordingValid: boolean }) {
  const { t } = useI18n();
  const selectId = useId();
  const cameras = useApiQuery<Camera[]>("/api/v1/cameras", { refreshMs: 10_000 });
  const running = (cameras.data ?? []).filter((camera) => camera.live.state === "live");
  const [chosen, setChosen] = useState<number | null>(null);
  const cameraId = running.some((c) => c.id === chosen) ? chosen : (running[0]?.id ?? null);
  const [result, setResult] = useState<{ preview: UniformPreview; wording: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const wording = JSON.stringify(wordingBody(draft));
  const run = async () => {
    if (cameraId === null) return;
    setLoading(true);
    setError(null);
    try {
      const preview = await apiJson<UniformPreview>("/api/v1/policy/preview", {
        method: "POST",
        body: JSON.stringify({ camera_id: cameraId, ...wordingBody(draft) }),
      });
      setResult({ preview, wording });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const preview = result?.preview;
  const counts = new Map<Verdict, number>();
  for (const person of preview?.people ?? []) {
    const verdict = verdictOf(person);
    counts.set(verdict, (counts.get(verdict) ?? 0) + 1);
  }

  return (
    <Card>
      <CardHeader title={t("policy.preview.title")} icon={<ScanEye />} description={t("policy.preview.description")} />
      <CardBody className="flex flex-col gap-4">
        {!cameras.data ? (
          <Skeleton className="h-9 w-full" />
        ) : running.length === 0 ? (
          <EmptyState
            icon={<Cctv />}
            title={t("policy.preview.noCameras")}
            description={t("policy.preview.noCamerasHint")}
            action={
              <ButtonLink href="/cameras" variant="secondary">
                {t("policy.preview.openMonitoring")}
              </ButtonLink>
            }
          />
        ) : (
          <>
            <div className="flex flex-wrap items-end gap-2">
              <div className="flex min-w-48 flex-1 flex-col gap-1.5">
                <Label htmlFor={selectId}>{t("policy.preview.camera")}</Label>
                <Select id={selectId} value={cameraId ?? ""} onChange={(e) => setChosen(Number(e.target.value))}>
                  {running.map((camera) => (
                    <option key={camera.id} value={camera.id}>
                      {camera.name}
                    </option>
                  ))}
                </Select>
              </div>
              <Button onClick={() => void run()} loading={loading} disabled={!wordingValid || cameraId === null}>
                {preview ? <RotateCw /> : <Eye />}
                {preview ? t("policy.preview.again") : t("policy.preview.run")}
              </Button>
            </div>

            {error && <Callout tone="danger" title={t("policy.preview.failed")}>{error}</Callout>}

            {preview ? (
              <div className="flex flex-col gap-3">
                {result.wording !== wording && <Callout tone="warning">{t("policy.preview.stale")}</Callout>}
                <div
                  dir="ltr"
                  className="relative mx-auto overflow-hidden rounded-lg bg-black ring-1 ring-border"
                  // Full width, but never taller than 60% of the screen (portrait cameras).
                  style={{
                    aspectRatio: `${preview.width} / ${preview.height}`,
                    width: `min(100%, calc(60vh * ${preview.width / preview.height}))`,
                  }}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element -- a data URL from the API */}
                  <img src={preview.image} alt={t("policy.preview.imageAlt")} className="size-full object-contain" />
                  {preview.people.map((person) => (
                    <PersonBox key={person.track} person={person} threshold={preview.uniform_threshold} />
                  ))}
                </div>
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="font-medium">
                    {t("policy.preview.summary", { count: preview.people.length })}
                  </span>
                  {[...counts.entries()].map(([verdict, count]) => (
                    <Badge key={verdict} tone={VERDICTS[verdict].tone} dot>
                      {t(VERDICTS[verdict].label)}
                      <span className="tabular">{formatNumber(count)}</span>
                    </Badge>
                  ))}
                </div>
                {preview.people.length === 0 && <p className="text-sm text-muted-foreground">{t("policy.preview.nobody")}</p>}
                <p className="text-xs text-muted-foreground">{t("policy.preview.oneLook")}</p>
              </div>
            ) : (
              <div className="grid aspect-video place-items-center rounded-lg border border-dashed border-border-strong/70 text-sm text-muted-foreground">
                {t("policy.preview.empty")}
              </div>
            )}
          </>
        )}
      </CardBody>
    </Card>
  );
}

function PersonBox({ person, threshold }: { person: PreviewPerson; threshold: number }) {
  const { t } = useI18n();
  const verdict = VERDICTS[verdictOf(person)];
  const [x1, y1, x2, y2] = person.box;
  const label = `${trackNumber(person.track)} ${t(verdict.label)}`;
  const detail =
    person.margin !== null
      ? t("policy.preview.margin", {
          value: formatNumber(person.margin, signed),
          needed: formatNumber(threshold, signed),
        })
      : undefined;
  return (
    <div
      className={cn("absolute rounded-sm border-2", verdict.box)}
      style={{ left: `${x1 * 100}%`, top: `${y1 * 100}%`, width: `${(x2 - x1) * 100}%`, height: `${(y2 - y1) * 100}%` }}
      title={detail ? `${label} · ${detail}` : label}
    >
      <span
        className={cn(
          "absolute start-0 max-w-[16rem] truncate rounded-sm px-1.5 py-0.5 text-[11px] leading-4 font-medium text-white",
          verdict.tag,
          // Labels go above the box, or inside it when the box touches the top.
          y1 < 0.06 ? "top-0" : "bottom-full mb-0.5",
        )}
      >
        {label}
      </span>
    </div>
  );
}
