"use client";

import {
  Cpu,
  FileVideo,
  Maximize2,
  Pencil,
  Plus,
  Power,
  Radio,
  RotateCw,
  ScanEye,
  Shirt,
  Timer,
  Trash2,
  UsersRound,
  Video,
  VideoOff,
  Webcam,
} from "lucide-react";
import { type ReactNode, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { toast } from "sonner";

import { useCurrentUser } from "@/components/auth/AuthProvider";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button, ButtonLink } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Dialog, useConfirm } from "@/components/ui/dialog";
import { DetailRow, PageHeader } from "@/components/ui/display";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { type MessageKeys, useI18n } from "@/i18n";
import { isAdmin } from "@/lib/access";
import { apiJson, apiUrl, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatNumber } from "@/lib/format";
import type { Camera, CameraKind, CameraState, LiveVideoStatus, Readiness, SitePolicy } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

import { CameraForm } from "./CameraForm";
import { ZoneEditor } from "./ZoneEditor";

const subscribeNever = () => () => {};
const inBrowser = () => true;

/** The server setting that switches video processing on (a name, not translated). */
const CAMERA_SETTING = "UNISHIELD_CAMERA_ENABLED";

const NO_CAMERAS: Camera[] = [];

/** The colours the server draws on the video (app/cv/pipeline.py), as CSS. */
const LEGEND: { swatch: string; label: MessageKeys }[] = [
  { swatch: "bg-[#28aa3c]", label: "monitoring.legend.compliant" },
  { swatch: "bg-[#dc2828]", label: "monitoring.legend.violation" },
  { swatch: "bg-[#963caa]", label: "monitoring.legend.woman" },
  { swatch: "bg-[#1e78c8]", label: "monitoring.legend.man" },
  { swatch: "bg-[#828282]", label: "monitoring.legend.checking" },
  { swatch: "bg-[#828282] opacity-50", label: "monitoring.legend.notWatched" },
  { swatch: "h-0.5 rounded-none bg-[#dc2828]", label: "monitoring.legend.proximity" },
  { swatch: "bg-transparent ring-2 ring-[#1496aa]", label: "monitoring.legend.watchZone" },
  { swatch: "bg-transparent ring-2 ring-[#5a646e]", label: "monitoring.legend.ignoreZone" },
];

const STATE: Record<CameraState, { tone: BadgeTone; dot: string }> = {
  live: { tone: "danger", dot: "bg-danger" },
  connecting: { tone: "info", dot: "bg-info" },
  offline: { tone: "warning", dot: "bg-warning" },
  stopped: { tone: "warning", dot: "bg-warning" },
  disabled: { tone: "neutral", dot: "bg-subtle-foreground" },
};

const KIND_ICON: Record<CameraKind, typeof Webcam> = { webcam: Webcam, stream: Radio, file: FileVideo };

const oneDecimal = { minimumFractionDigits: 1, maximumFractionDigits: 1 };

type Editor = { open: boolean; camera: Camera | null };

export function LiveMonitoring() {
  const { t, rich } = useI18n();
  const me = useCurrentUser();
  const admin = isAdmin(me.role);
  const cameras = useApiQuery<Camera[]>("/api/v1/cameras", { refreshMs: 5_000 });
  const health = useApiQuery<Readiness>("/health/ready", { refreshMs: 10_000 });
  const policy = useApiQuery<SitePolicy>("/api/v1/policy", { refreshMs: 30_000 }).data;
  const [chosen, setChosen] = useState<number | null>(null);
  const [editor, setEditor] = useState<Editor>({ open: false, camera: null });
  const [zoning, setZoning] = useState<Camera | null>(null);
  const [confirm, confirmDialog] = useConfirm();

  const list = cameras.data ?? NO_CAMERAS;
  // The chosen camera, else the first one switched on (the server's default view).
  const selected = list.find((c) => c.id === chosen) ?? list.find((c) => c.enabled) ?? list[0];
  const video = useApiQuery<LiveVideoStatus>(selected ? `/api/v1/cameras/${selected.id}/status` : null, {
    refreshMs: 2_000,
  });
  const status = video.data && video.data.camera_id === selected?.key ? video.data : undefined;
  const stats = status?.running && status.camera_connected ? status : undefined;
  const model = health.data?.components.model;
  const live = list.filter((c) => c.live.state === "live").length;

  const onSaved = (saved: Camera) => {
    cameras.mutate((current) => {
      const all = current ?? [];
      return all.some((c) => c.id === saved.id) ? all.map((c) => (c.id === saved.id ? saved : c)) : [...all, saved];
    });
    setChosen(saved.id);
    setEditor({ open: false, camera: null });
    setZoning(null);
    cameras.reload();
  };

  const turnOn = async (camera: Camera) => {
    try {
      onSaved(await apiJson<Camera>(`/api/v1/cameras/${camera.id}`, { method: "PATCH", body: JSON.stringify({ enabled: true }) }));
      toast.success(t("monitoring.cameras.turnedOn"), { description: camera.name });
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const remove = async (camera: Camera) => {
    const name = <bdi>{camera.name}</bdi>;
    const confirmed = await confirm({
      title: rich("monitoring.cameras.removeTitle", { name }),
      description: t("monitoring.cameras.removeText"),
      confirmLabel: t("common.actions.remove"),
      tone: "danger",
    });
    if (!confirmed) return;
    try {
      await apiJson(`/api/v1/cameras/${camera.id}`, { method: "DELETE" });
      cameras.mutate((current) => current?.filter((c) => c.id !== camera.id));
      if (chosen === camera.id) setChosen(null);
      toast.success(t("monitoring.cameras.removed"), { description: camera.name });
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const header = (
    <PageHeader
      title={t("monitoring.header.title")}
      description={t("monitoring.header.description")}
      actions={
        <>
          <ButtonLink href="/violations" variant="secondary">
            {t("monitoring.header.openReviewQueue")}
          </ButtonLink>
          {admin && (
            <Button onClick={() => setEditor({ open: true, camera: null })}>
              <Plus />
              {t("monitoring.cameras.add")}
            </Button>
          )}
        </>
      }
    />
  );

  const dialogs = (
    <>
      <Dialog
        open={editor.open}
        onClose={() => setEditor({ open: false, camera: null })}
        size="lg"
        title={
          editor.camera
            ? rich("monitoring.editor.editTitle", { name: <bdi>{editor.camera.name}</bdi> })
            : t("monitoring.editor.newTitle")
        }
        description={editor.camera ? t("monitoring.editor.editDescription") : t("monitoring.editor.newDescription")}
      >
        {editor.open && (
          <CameraForm
            key={editor.camera?.id ?? "new"}
            camera={editor.camera}
            onCancel={() => setEditor({ open: false, camera: null })}
            onSaved={onSaved}
          />
        )}
      </Dialog>
      <Dialog
        open={zoning !== null}
        onClose={() => setZoning(null)}
        size="xl"
        title={zoning ? rich("monitoring.zones.title", { name: <bdi>{zoning.name}</bdi> }) : ""}
        description={t("monitoring.zones.description")}
      >
        {zoning && (
          <ZoneEditor key={zoning.id} camera={zoning} onCancel={() => setZoning(null)} onSaved={onSaved} />
        )}
      </Dialog>
      {confirmDialog}
    </>
  );

  if (cameras.error && !cameras.data) {
    return (
      <>
        {header}
        <ErrorState message={cameras.error} onRetry={cameras.reload} />
      </>
    );
  }

  if (!cameras.loading && list.length === 0) {
    return (
      <>
        {header}
        <Card>
          <EmptyState
            icon={<Video />}
            title={t("monitoring.cameras.emptyTitle")}
            description={admin ? t("monitoring.cameras.emptyAdmin") : t("monitoring.cameras.emptyStaff")}
            action={
              admin && (
                <Button onClick={() => setEditor({ open: true, camera: null })}>
                  <Plus />
                  {t("monitoring.cameras.add")}
                </Button>
              )
            }
            className="py-16"
          />
        </Card>
        {dialogs}
      </>
    );
  }

  return (
    <>
      {header}

      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="flex min-w-0 flex-col gap-6">
          {selected ? (
            <CameraFeed
              key={selected.id}
              camera={selected}
              stats={stats}
              serverOff={status?.enabled === false && selected.enabled}
              onTurnOn={admin ? () => void turnOn(selected) : undefined}
              onZones={admin ? () => setZoning(selected) : undefined}
            />
          ) : (
            <Skeleton className="aspect-video w-full rounded-xl" />
          )}

          <Card>
            <CardHeader
              title={t("monitoring.cameras.title")}
              description={
                list.length > 0
                  ? `${t("monitoring.cameras.count", { count: list.length })} · ${t("monitoring.cameras.liveCount", {
                      live: formatNumber(live),
                      total: formatNumber(list.length),
                    })}`
                  : t("monitoring.cameras.description")
              }
              icon={<Video />}
            />
            <CardBody>
              {cameras.loading && !cameras.data ? (
                <div className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-3">
                  {Array.from({ length: 3 }, (_, i) => (
                    <Skeleton key={i} className="h-20" />
                  ))}
                </div>
              ) : (
                <ul className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-3">
                  {list.map((camera) => (
                    <CameraTile
                      key={camera.id}
                      camera={camera}
                      selected={camera.id === selected?.id}
                      onSelect={() => setChosen(camera.id)}
                      onEdit={admin ? () => setEditor({ open: true, camera }) : undefined}
                      onZones={admin ? () => setZoning(camera) : undefined}
                      onRemove={admin ? () => void remove(camera) : undefined}
                    />
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>
        </div>

        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader title={t("monitoring.pipeline.title")} description={t("monitoring.pipeline.description")} icon={<Cpu />} />
            <CardBody>
              <dl className="divide-y divide-border">
                <DetailRow label={t("monitoring.pipeline.camera")}>
                  {selected ? <StateText state={selected.live.state} /> : <Dash />}
                </DetailRow>
                <DetailRow label={t("monitoring.pipeline.model")}>
                  <StatusText status={model?.status} />
                </DetailRow>
                <DetailRow label={t("monitoring.pipeline.frameRate")}>
                  {stats ? (
                    <span
                      className="tabular"
                      title={t("monitoring.pipeline.cameraRate", { value: formatNumber(stats.capture_fps, oneDecimal) })}
                    >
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
                  {status?.engine ? (
                    <Engine label={status.detector ? `${status.detector} · ${status.engine}` : status.engine} />
                  ) : (
                    <Dash />
                  )}
                </DetailRow>
                <DetailRow label={t("monitoring.pipeline.recognition")}>
                  {status?.recognizer ? (
                    <Engine label={status.recognizer} />
                  ) : status?.recognition === "detector" ? (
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
            <CardHeader
              title={t("monitoring.policies.title")}
              icon={<Timer />}
              actions={
                admin && (
                  <ButtonLink href="/policy" variant="ghost" size="sm">
                    {t("monitoring.policies.edit")}
                  </ButtonLink>
                )
              }
            />
            <CardBody className="flex flex-col gap-3">
              <Policy
                icon={<UsersRound className="size-4" />}
                tone="bg-mixing/12 text-mixing"
                title={t("monitoring.policies.mixingTitle")}
                text={
                  policy && !policy.mixing_enabled
                    ? t("monitoring.policies.siteOff")
                    : !selected
                      ? t("monitoring.policies.mixingText")
                      : selected.mixing_enabled
                        ? t("monitoring.policies.mixingAt", {
                            distance: formatNumber(selected.mixing_distance_m, { maximumFractionDigits: 1 }),
                            seconds: formatNumber(policy?.mixing_min_seconds ?? 1, { maximumFractionDigits: 1 }),
                          })
                        : t("monitoring.policies.off")
                }
              />
              <Policy
                icon={<Shirt className="size-4" />}
                tone="bg-uniform/15 text-uniform"
                title={t("monitoring.policies.uniformTitle")}
                text={
                  policy && !policy.uniform_enabled
                    ? t("monitoring.policies.siteOff")
                    : selected && !selected.uniform_enabled
                      ? t("monitoring.policies.off")
                      : policy
                        ? t("monitoring.policies.uniformIs", { description: `\u2068${policy.uniform_description}\u2069` })
                        : t("monitoring.policies.uniformText")
                }
              />
              {selected && (
                <Policy
                  icon={<ScanEye className="size-4" />}
                  tone="bg-info/12 text-info"
                  title={t("monitoring.policies.zonesTitle")}
                  text={
                    selected.zones.length === 0
                      ? t("monitoring.policies.zonesAll")
                      : t("monitoring.policies.zonesSome", { count: selected.zones.length })
                  }
                />
              )}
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

      {dialogs}
    </>
  );
}

/** The live annotated video of one camera. Keyed by camera, so switching starts afresh. */
function CameraFeed({
  camera,
  stats,
  serverOff,
  onTurnOn,
  onZones,
}: {
  camera: Camera;
  stats: LiveVideoStatus | undefined;
  /** Video processing is switched off on the whole server. */
  serverOff: boolean;
  onTurnOn?: () => void;
  onZones?: () => void;
}) {
  const { t, rich } = useI18n();
  // The stream URL depends on the host the page was opened on, so the <img> is rendered
  // in the browser only (not while prerendering).
  const browser = useSyncExternalStore(subscribeNever, inBrowser, () => false);
  const [attempt, setAttempt] = useState(0);
  const [failedAttempt, setFailedAttempt] = useState<number | null>(null);
  const [loadedAttempt, setLoadedAttempt] = useState<number | null>(null);
  const viewer = useRef<HTMLDivElement>(null);
  const image = useRef<HTMLImageElement>(null);

  const state = camera.live.state;
  const off = !camera.enabled || serverOff;
  // Offline when the stream failed to load, or when the server reports the camera
  // unreachable (the last frame would otherwise stay on screen looking live). The
  // stream is opened again as soon as the server reports the camera back.
  const offline = !off && (failedAttempt === attempt || state === "offline" || state === "stopped");
  const showing = !off && !offline && loadedAttempt === attempt;

  // Browsers do not all fire `load` for a multipart MJPEG stream, so also watch for the
  // first decoded frame.
  useEffect(() => {
    if (off || showing || offline) return;
    const timer = window.setInterval(() => {
      if ((image.current?.naturalWidth ?? 0) > 0) setLoadedAttempt(attempt);
    }, 400);
    return () => window.clearInterval(timer);
  }, [attempt, off, showing, offline]);

  // A camera that failed to load is tried again once the server reports it live.
  useEffect(() => {
    if (offline && state === "live") {
      const timer = window.setTimeout(() => setAttempt((n) => n + 1), 0);
      return () => window.clearTimeout(timer);
    }
  }, [offline, state]);

  const retry = () => setAttempt((n) => n + 1);
  const fullscreen = () => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void viewer.current?.requestFullscreen();
  };
  const KindIcon = KIND_ICON[camera.kind];

  let message: ReactNode = null;
  if (off) {
    message = (
      <Notice icon={<Power className="size-5" aria-hidden="true" />} title={t("monitoring.feed.unavailable")}>
        {serverOff
          ? rich("monitoring.feed.disabled", { setting: <bdi className="font-mono">{CAMERA_SETTING}</bdi> })
          : t("monitoring.cameras.cameraOff")}
        {!serverOff && onTurnOn && (
          <Button variant="secondary" size="sm" onClick={onTurnOn} className="mt-1">
            <Power />
            {t("monitoring.cameras.turnOn")}
          </Button>
        )}
      </Notice>
    );
  } else if (offline) {
    message = (
      <Notice icon={<VideoOff className="size-5" aria-hidden="true" />} title={t("monitoring.feed.unavailable")}>
        {camera.live.error ? <bdi>{camera.live.error}</bdi> : t("monitoring.feed.notStreaming")}
        <Button variant="secondary" size="sm" onClick={retry} className="mt-1">
          <RotateCw />
          {t("common.actions.tryAgain")}
        </Button>
      </Notice>
    );
  } else if (!showing) {
    message = <p className="animate-pulse text-sm text-white/60">{t("monitoring.feed.connectingToCamera")}</p>;
  }

  return (
    <Card className="overflow-hidden">
      <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="relative flex size-2.5 shrink-0">
            {showing && <span className="absolute inset-0 animate-live-ping rounded-full bg-danger opacity-70" />}
            <span className={cn("relative size-2.5 rounded-full", showing ? "bg-danger" : "bg-subtle-foreground")} />
          </span>
          <KindIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
          <p className="truncate text-sm font-semibold">
            <bdi>{camera.name}</bdi>
          </p>
          <Badge tone={showing ? "danger" : STATE[off ? "disabled" : offline ? "offline" : "connecting"].tone}>
            {t(showing ? "monitoring.feed.live" : off ? "monitoring.state.disabled" : offline ? "monitoring.feed.offline" : "monitoring.feed.connecting")}
          </Badge>
          {showing && stats && (
            <span className="tabular shrink-0 text-xs text-muted-foreground">
              {t("monitoring.pipeline.frameRateValue", { value: formatNumber(stats.fps, oneDecimal) })}
            </span>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {onZones && (
            <Button variant="ghost" size="sm" onClick={onZones} title={t("monitoring.cameras.zones", { name: camera.name })}>
              <ScanEye />
              {t("monitoring.zones.open")}
            </Button>
          )}
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={retry}
            disabled={off}
            aria-label={t("monitoring.feed.reconnect")}
            title={t("monitoring.feed.reconnect")}
          >
            <RotateCw />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={fullscreen}
            disabled={!showing}
            aria-label={t("monitoring.feed.fullScreen")}
            title={t("monitoring.feed.fullScreen")}
          >
            <Maximize2 />
          </Button>
        </div>
      </div>

      <div ref={viewer} className="relative aspect-video w-full bg-[#05070d]">
        {browser && !off && !offline && (
          // An MJPEG stream: next/image cannot optimise a never-ending multipart response.
          // eslint-disable-next-line @next/next/no-img-element
          <img
            key={attempt}
            ref={image}
            src={`${apiUrl(`/api/v1/cameras/${camera.id}/stream`)}?attempt=${attempt}`}
            alt={t("monitoring.feed.alt")}
            className="absolute inset-0 size-full object-contain"
            onLoad={() => setLoadedAttempt(attempt)}
            onError={() => setFailedAttempt(attempt)}
          />
        )}
        {message && <div className="absolute inset-0 grid place-items-center p-6 text-center">{message}</div>}
      </div>
    </Card>
  );
}

function Notice({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <div className="flex max-w-sm flex-col items-center gap-3 text-white/80">
      <span className="grid size-12 place-items-center rounded-xl bg-white/8 ring-1 ring-white/10">{icon}</span>
      <p className="text-sm font-semibold text-white">{title}</p>
      <div className="flex flex-col items-center gap-3 text-xs text-white/60">{children}</div>
    </div>
  );
}

function CameraTile({
  camera,
  selected,
  onSelect,
  onEdit,
  onZones,
  onRemove,
}: {
  camera: Camera;
  selected: boolean;
  onSelect: () => void;
  onEdit?: () => void;
  onZones?: () => void;
  onRemove?: () => void;
}) {
  const { t } = useI18n();
  const KindIcon = KIND_ICON[camera.kind];
  const { state } = camera.live;
  const name = <bdi>{camera.name}</bdi>;
  const nameText = camera.name;

  return (
    <li
      className={cn(
        "group relative flex items-start gap-3 rounded-lg border p-3 transition-colors",
        selected ? "border-primary bg-primary/5 ring-1 ring-primary" : "border-border hover:bg-surface-muted",
      )}
    >
      <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-surface-sunken text-muted-foreground">
        <KindIcon className="size-4" aria-hidden="true" />
      </span>
      <div className="min-w-0 flex-1">
        <button
          type="button"
          onClick={onSelect}
          aria-pressed={selected}
          className="block w-full truncate text-start text-sm font-medium after:absolute after:inset-0 after:rounded-lg focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-ring"
        >
          {name}
        </button>
        <p className="truncate text-xs text-muted-foreground">
          {camera.location ? <bdi>{camera.location}</bdi> : t(`monitoring.kind.${camera.kind}`)}
        </p>
        <div className="mt-1.5 flex items-center gap-2">
          <Badge tone={STATE[state].tone} dot>
            {t(`monitoring.state.${state}`)}
          </Badge>
          {state === "live" && (
            <span className="tabular text-xs text-muted-foreground">
              {t("monitoring.cameras.people", { count: camera.live.people })}
            </span>
          )}
        </div>
      </div>
      {(onEdit || onRemove) && (
        <div className="relative z-10 flex shrink-0 gap-0.5">
          {onEdit && (
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={onEdit}
              aria-label={t("monitoring.cameras.edit", { name: nameText })}
              title={t("common.actions.edit")}
            >
              <Pencil />
            </Button>
          )}
          {onZones && (
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={onZones}
              aria-label={t("monitoring.cameras.zones", { name: nameText })}
              title={t("monitoring.zones.open")}
            >
              <ScanEye />
            </Button>
          )}
          {onRemove && (
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={onRemove}
              aria-label={t("monitoring.cameras.remove", { name: nameText })}
              title={t("common.actions.remove")}
            >
              <Trash2 />
            </Button>
          )}
        </div>
      )}
    </li>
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
  if (!status) return <Dash />;
  const known = STATUS[status];
  // An unknown status from the server is shown as it is.
  if (!known) return <bdi className="text-muted-foreground">{status}</bdi>;
  return <span className={known[1]}>{t(known[0])}</span>;
}

const STATE_TEXT: Record<CameraState, string> = {
  live: "text-success",
  connecting: "text-info",
  offline: "text-danger",
  stopped: "text-warning",
  disabled: "text-muted-foreground",
};

function StateText({ state }: { state: CameraState }) {
  const { t } = useI18n();
  return <span className={STATE_TEXT[state]}>{t(`monitoring.state.${state}`)}</span>;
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
    <span className="tabular">{t("monitoring.pipeline.milliseconds", { value: formatNumber(Math.round(value)) })}</span>
  );
}

function Policy({ icon, tone, title, text }: { icon: ReactNode; tone: string; title: string; text: string }) {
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
