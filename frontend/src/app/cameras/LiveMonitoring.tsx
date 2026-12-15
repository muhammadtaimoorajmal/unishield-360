"use client";

import { Cpu, Maximize2, RotateCw, Shirt, Timer, UsersRound, VideoOff } from "lucide-react";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { Badge } from "@/components/ui/badge";
import { Button, ButtonLink } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { DetailRow, PageHeader } from "@/components/ui/display";
import { apiUrl } from "@/lib/api";
import { cn } from "@/lib/cn";
import type { Readiness } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

const subscribeNever = () => () => {};
const streamUrlInBrowser = () => apiUrl("/api/v1/video_feed");

const LEGEND = [
  { swatch: "bg-[#00ff00]", label: "Compliant / no issue" },
  { swatch: "bg-[#ff0000]", label: "Possible violation" },
  { swatch: "bg-[#a0a0a0]", label: "Detected, policy not applied" },
];

export function LiveMonitoring() {
  // The stream URL depends on the host the page was opened on, so it is resolved in the
  // browser only (null while prerendering).
  const streamUrl = useSyncExternalStore(subscribeNever, streamUrlInBrowser, () => null);
  const [attempt, setAttempt] = useState(0);
  const [failedAttempt, setFailedAttempt] = useState<number | null>(null);
  const [loadedAttempt, setLoadedAttempt] = useState<number | null>(null);
  const viewer = useRef<HTMLDivElement>(null);
  const image = useRef<HTMLImageElement>(null);
  const health = useApiQuery<Readiness>("/health/ready", { refreshMs: 10_000 });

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
        title="Live monitoring"
        description="Detections are drawn on the feed in real time. Possible violations are saved with evidence and sent to the review queue."
        actions={
          <ButtonLink href="/violations" variant="secondary">
            Open review queue
          </ButtonLink>
        }
      />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <Card className="overflow-hidden">
          <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
            <div className="flex items-center gap-2.5">
              <span className="relative flex size-2.5">
                {live && <span className="absolute inset-0 animate-live-ping rounded-full bg-danger opacity-70" />}
                <span className={cn("relative size-2.5 rounded-full", live ? "bg-danger" : "bg-subtle-foreground")} />
              </span>
              <p className="text-sm font-semibold">Camera 1</p>
              <Badge tone={live ? "danger" : "neutral"}>{live ? "Live" : offline ? "Offline" : "Connecting"}</Badge>
            </div>
            <div className="flex items-center gap-1">
              <Button variant="ghost" size="icon-sm" onClick={retry} aria-label="Reconnect" title="Reconnect">
                <RotateCw />
              </Button>
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={fullscreen}
                disabled={!live}
                aria-label="Full screen"
                title="Full screen"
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
                alt="Live camera feed with detections"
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
                    <p className="text-sm font-semibold text-white">Camera feed unavailable</p>
                    <p className="text-xs text-white/60">
                      {camera?.status === "disabled"
                        ? "The camera pipeline is switched off on the server (UNISHIELD_CAMERA_ENABLED)."
                        : camera?.detail ?? "The server is not streaming right now."}
                    </p>
                    <Button variant="secondary" size="sm" onClick={retry} className="mt-1">
                      <RotateCw />
                      Try again
                    </Button>
                  </div>
                ) : (
                  <p className="animate-pulse text-sm text-white/60">Connecting to camera…</p>
                )}
              </div>
            )}
          </div>
        </Card>

        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader title="Pipeline" description="Live status from the server" icon={<Cpu />} />
            <CardBody>
              <dl className="divide-y divide-border">
                <DetailRow label="Camera">
                  <StatusText status={camera?.status} />
                </DetailRow>
                <DetailRow label="Throughput">
                  <span className="tabular">{camera?.status === "ok" ? camera.detail : "—"}</span>
                </DetailRow>
                <DetailRow label="Detection model">
                  <StatusText status={model?.status} />
                </DetailRow>
              </dl>
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Active policies" icon={<Timer />} />
            <CardBody className="flex flex-col gap-3">
              <Policy
                icon={<UsersRound className="size-4" />}
                tone="bg-mixing/12 text-mixing"
                title="Gender mixing"
                text="A man and a woman detected close together."
              />
              <Policy
                icon={<Shirt className="size-4" />}
                tone="bg-uniform/15 text-uniform"
                title="Uniform (men only)"
                text="White shirt with grey or black trousers."
              />
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Overlay legend" />
            <CardBody>
              <ul className="flex flex-col gap-2.5">
                {LEGEND.map(({ swatch, label }) => (
                  <li key={label} className="flex items-center gap-3 text-sm">
                    <span className={cn("size-3 rounded-sm ring-1 ring-black/10", swatch)} aria-hidden="true" />
                    {label}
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

function StatusText({ status }: { status: string | undefined }) {
  if (!status) return <span className="text-muted-foreground">—</span>;
  const map: Record<string, [string, string]> = {
    ok: ["Operational", "text-success"],
    degraded: ["Degraded", "text-warning"],
    down: ["Down", "text-danger"],
    disabled: ["Disabled", "text-muted-foreground"],
  };
  const [label, tone] = map[status] ?? [status, "text-muted-foreground"];
  return <span className={tone}>{label}</span>;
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
