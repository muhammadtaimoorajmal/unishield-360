"use client";

import { Cpu, Maximize2, RotateCw, Shirt, Timer, UsersRound, VideoOff } from "lucide-react";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { Badge } from "@/components/ui/badge";
import { Button, ButtonLink } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { DetailRow, PageHeader } from "@/components/ui/display";
import { type MessageKeys, useI18n } from "@/i18n";
import { apiUrl } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatNumber } from "@/lib/format";
import type { LiveVideoStatus, Readiness } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

const subscribeNever = () => () => {};
const streamUrlInBrowser = () => apiUrl("/api/v1/video_feed");

/** The server setting that switches the camera pipeline on (a name, not translated). */
const CAMERA_SETTING = "UNISHIELD_CAMERA_ENABLED";

/** The colours the server draws on the video (app/cv/pipeline.py), as CSS. */
const LEGEND: { swatch: string; label: MessageKeys }[] = [
  { swatch: "bg-[#28aa3c]", label: "monitoring.legend.compliant" },
  { swatch: "bg-[#dc2828]", label: "monitoring.legend.violation" },
  { swatch: "bg-[#963caa]", label: "monitoring.legend.woman" },
  { swatch: "bg-[#1e78c8]", label: "monitoring.legend.man" },
  { swatch: "bg-[#828282]", label: "monitoring.legend.checking" },
  { swatch: "h-0.5 rounded-none bg-[#dc2828]", label: "monitoring.legend.proximity" },
];

const oneDecimal = { minimumFractionDigits: 1, maximumFractionDigits: 1 };

export function LiveMonitoring() {
  const { t, rich } = useI18n();
  // The stream URL depends on the host the page was opened on, so it is resolved in the
  // browser only (null while prerendering).
  const streamUrl = useSyncExternalStore(subscribeNever, streamUrlInBrowser, () => null);
  const [attempt, setAttempt] = useState(0);
  const [failedAttempt, setFailedAttempt] = useState<number | null>(null);
  const [loadedAttempt, setLoadedAttempt] = useState<number | null>(null);
  const viewer = useRef<HTMLDivElement>(null);
  const image = useRef<HTMLImageElement>(null);
  const health = useApiQuery<Readiness>("/health/ready", { refreshMs: 10_000 });
  const video = useApiQuery<LiveVideoStatus>("/api/v1/video_feed/status", { refreshMs: 2_000 });
  const stats = video.data?.running && video.data.camera_connected ? video.data : undefined;

  const camera = health.data?.components.camera;
  const model = health.data?.components.model;
  const offline = failedAttempt === attempt;
  const live = !offline && loadedAttempt === attempt;

  // Browsers do not all fire `load` for a multipart MJPEG stream, so also watch for the
  // first decoded frame.
  useEffect(() => {
    if (live || offline) return;
    const timer = window.setInterval(() => {
      if ((image.current?.naturalWidth ?? 0) > 0) setLoadedAttempt(attempt);
    }, 400);
    return () => window.clearInterval(timer);
  }, [attempt, live, offline]);

  const retry = () => setAttempt((n) => n + 1);
  const fullscreen = () => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void viewer.current?.requestFullscreen();
  };

  return (
    <>
      <PageHeader
        title={t("monitoring.header.title")}
        description={t("monitoring.header.description")}
        actions={
          <ButtonLink href="/violations" variant="secondary">
            {t("monitoring.header.openReviewQueue")}
          </ButtonLink>
        }
      />

      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <Card className="overflow-hidden">
          <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
            <div className="flex items-center gap-2.5">
              <span className="relative flex size-2.5">
                {live && <span className="absolute inset-0 animate-live-ping rounded-full bg-danger opacity-70" />}
                <span className={cn("relative size-2.5 rounded-full", live ? "bg-danger" : "bg-subtle-foreground")} />
              </span>
              <p className="text-sm font-semibold">{t("monitoring.feed.cameraName", { number: 1 })}</p>
              <Badge tone={live ? "danger" : "neutral"}>
                {t(live ? "monitoring.feed.live" : offline ? "monitoring.feed.offline" : "monitoring.feed.connecting")}
              </Badge>
              {live && stats && (
                <span className="tabular text-xs text-muted-foreground">
                  {t("monitoring.pipeline.frameRateValue", { value: formatNumber(stats.fps, oneDecimal) })}
                </span>
              )}
            </div>
            <div className="flex items-center gap-1">
              <Button variant="ghost" size="icon-sm" onClick={retry} aria-label={t("monitoring.feed.reconnect")}
                title={t("monitoring.feed.reconnect")}>
                <RotateCw />
              </Button>
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={fullscreen}
                disabled={!live}
                aria-label={t("monitoring.feed.fullScreen")}
                title={t("monitoring.feed.fullScreen")}
              >
                <Maximize2 />
              </Button>
            </div>
          </div>

          <div ref={viewer} className="relative aspect-video w-full bg-[#05070d]">
            {streamUrl && !offline && (
              // An MJPEG stream: next/image cannot optimise a never-ending multipart response.
              // eslint-disable-next-line @next/next/no-img-element
              <img
                key={attempt}
                ref={image}
                src={`${streamUrl}?attempt=${attempt}`}
                alt={t("monitoring.feed.alt")}
                className="absolute inset-0 size-full object-contain"
                onLoad={() => setLoadedAttempt(attempt)}
                onError={() => setFailedAttempt(attempt)}
              />
            )}
            {!live && (
              <div className="absolute inset-0 grid place-items-center p-6 text-center">
                {offline ? (
                  <div className="flex max-w-sm flex-col items-center gap-3 text-white/80">
                    <span className="grid size-12 place-items-center rounded-xl bg-white/8 ring-1 ring-white/10">
                      <VideoOff className="size-5" aria-hidden="true" />
                    </span>
                    <p className="text-sm font-semibold text-white">{t("monitoring.feed.unavailable")}</p>
                    <p className="text-xs text-white/60">
                      {camera?.status === "disabled"
                        ? rich("monitoring.feed.disabled", {
                            setting: <bdi className="font-mono">{CAMERA_SETTING}</bdi>,
                          })
                        : camera?.detail ?? t("monitoring.feed.notStreaming")}
                    </p>
                    <Button variant="secondary" size="sm" onClick={retry} className="mt-1">
                      <RotateCw />
                      {t("common.actions.tryAgain")}
                    </Button>
                  </div>
                ) : (
                  <p className="animate-pulse text-sm text-white/60">{t("monitoring.feed.connectingToCamera")}</p>
                )}
              </div>
            )}
          </div>
        </Card>

        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader title={t("monitoring.pipeline.title")}
              description={t("monitoring.pipeline.description")}
               icon={<Cpu />} />
            <CardBody>
              <dl className="divide-y divide-border">
                <DetailRow label={t("monitoring.pipeline.camera")}>
                  <StatusText status={camera?.status} />
                </DetailRow>
                <DetailRow label={t("monitoring.pipeline.model")}>
                  <StatusText status={model?.status} />
                </DetailRow>
                <DetailRow label={t("monitoring.pipeline.frameRate")}>
                  {stats ? (
                    <span className="tabular" title={t("monitoring.pipeline.cameraRate", {
                      value: formatNumber(stats.capture_fps, oneDecimal),
                    })}>
                      {t("monitoring.pipeline.frameRateValue", { value: formatNumber(stats.fps, oneDecimal) })}
                    </span>
                  ) : (
                    <Dash />
                  )}
                </DetailRow>
                <DetailRow label={t("monitoring.pipeline.delay")}>
                  <Milliseconds value={stats?.latency_ms} />
                </DetailRow>
                <DetailRow label={t("monitoring.pipeline.detection")}>
                  <Milliseconds value={stats?.model_loaded ? stats.inference_ms : undefined} />
                </DetailRow>
                <DetailRow label={t("monitoring.pipeline.detector")}>
                  {video.data?.engine ? (
                    <Engine
                      label={video.data.detector ? `${video.data.detector} · ${video.data.engine}` : video.data.engine}
                    />
                  ) : (
                    <Dash />
                  )}
                </DetailRow>
                <DetailRow label={t("monitoring.pipeline.recognition")}>
                  {video.data?.recognizer ? (
                    <Engine label={video.data.recognizer} />
                  ) : video.data?.recognition === "detector" ? (
                    <span className="whitespace-normal text-muted-foreground">{t("monitoring.pipeline.builtIn")}</span>
                  ) : (
                    <Dash />
                  )}
                </DetailRow>
                <DetailRow label={t("monitoring.pipeline.recognitionTime")}>
                  {stats?.recognizer && stats.recognition_ms > 0 ? (
                    <span className="tabular">
                      {t("monitoring.pipeline.perPerson", { value: formatNumber(Math.round(stats.recognition_ms)) })}
                    </span>
                  ) : (
                    <Dash />
                  )}
                </DetailRow>
                <DetailRow label={t("monitoring.pipeline.people")}>
                  {stats ? <span className="tabular">{formatNumber(stats.people)}</span> : <Dash />}
                </DetailRow>
                <DetailRow label={t("monitoring.pipeline.skipped")}>
                  {stats ? (
                    <span className="tabular" title={t("monitoring.pipeline.skippedHint")}>
                      {formatNumber(stats.frames_dropped)}
                    </span>
                  ) : (
                    <Dash />
                  )}
                </DetailRow>
              </dl>
            </CardBody>
          </Card>

          <Card>
            <CardHeader title={t("monitoring.policies.title")} icon={<Timer />} />
            <CardBody className="flex flex-col gap-3">
              <Policy
                icon={<UsersRound className="size-4" />}
                tone="bg-mixing/12 text-mixing"
                title={t("monitoring.policies.mixingTitle")}
                text={t("monitoring.policies.mixingText")}
              />
              <Policy
                icon={<Shirt className="size-4" />}
                tone="bg-uniform/15 text-uniform"
                title={t("monitoring.policies.uniformTitle")}
                text={t("monitoring.policies.uniformText")}
              />
            </CardBody>
          </Card>

          <Card>
            <CardHeader title={t("monitoring.legend.title")} />
            <CardBody>
              <ul className="flex flex-col gap-2.5">
                {LEGEND.map(({ swatch, label }) => (
                  <li key={label} className="flex items-center gap-3 text-sm">
                    <span className={cn("size-3 rounded-sm ring-1 ring-black/10", swatch)} aria-hidden="true" />
                    {t(label)}
                  </li>
                ))}
              </ul>
            </CardBody>
          </Card>
        </div>
      </div>
    </>
  );
}

const STATUS: Record<string, [MessageKeys, string]> = {
  ok: ["shell.status.component.ok", "text-success"],
  degraded: ["shell.status.component.degraded", "text-warning"],
  down: ["shell.status.component.down", "text-danger"],
  disabled: ["shell.status.component.disabled", "text-muted-foreground"],
};

function StatusText({ status }: { status: string | undefined }) {
  const { t } = useI18n();
  if (!status) return <span className="text-muted-foreground">—</span>;
  const known = STATUS[status];
  // An unknown status from the server is shown as it is.
  if (!known) return <bdi className="text-muted-foreground">{status}</bdi>;
  return <span className={known[1]}>{t(known[0])}</span>;
}

function Dash() {
  return <span className="text-muted-foreground">—</span>;
}

/**
 * "openvino · GPU (Intel Iris Xe Graphics)": the engine, then the device on its own line.
 * Also used for "YOLOX-tiny · openvino · GPU": the model, then where it runs.
 * Each line follows the page direction; the names inside are isolated left-to-right text.
 */
function Engine({ label }: { label: string }) {
  const [engine, ...device] = label.split(" · ");
  // Engine and device names come from the server and are not translated.
  return (
    <span className="block whitespace-normal leading-snug" title={label}>
      <span className="block">
        <bdi>{engine}</bdi>
      </span>
      {device.length > 0 && (
        <span className="block text-xs font-normal text-muted-foreground">
          <bdi>{device.join(" · ")}</bdi>
        </span>
      )}
    </span>
  );
}

function Milliseconds({ value }: { value: number | undefined }) {
  const { t } = useI18n();
  if (value === undefined || value <= 0) return <Dash />;
  return (
    <span className="tabular">
      {t("monitoring.pipeline.milliseconds", { value: formatNumber(Math.round(value)) })}
    </span>
  );
}

function Policy({ icon, tone, title, text }: { icon: React.ReactNode; tone: string; title: string; text: string }) {
  return (
    <div className="flex gap-3">
      <span className={cn("grid size-8 shrink-0 place-items-center rounded-lg", tone)}>{icon}</span>
      <div>
        <p className="text-sm font-medium">{title}</p>
        <p className="text-xs text-muted-foreground">{text}</p>
      </div>
    </div>
  );
}
