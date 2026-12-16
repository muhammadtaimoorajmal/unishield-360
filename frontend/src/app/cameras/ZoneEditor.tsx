"use client";

import { Check, EyeOff, ImageOff, Plus, RotateCw, ScanEye, Trash2, X } from "lucide-react";
import { type PointerEvent, useRef, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { DialogFormFooter } from "@/components/ui/dialog";
import { Callout } from "@/components/ui/feedback";
import { Field, Input } from "@/components/ui/form";
import { Segmented } from "@/components/ui/segmented";
import { useI18n } from "@/i18n";
import { apiJson, apiUrl, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatNumber } from "@/lib/format";
import type { Camera, Zone, ZoneKind } from "@/lib/types";

/** Limits enforced by the server (app/cv/zones.py). */
const MAX_ZONES = 12;
const MAX_POINTS = 32;
/** The analysed picture is 640 × 480 unless the server was configured otherwise. */
const FALLBACK_SIZE = { width: 640, height: 480 };

type Point = [number, number];
type Picture = "loading" | "ready" | "failed";

/** Outline and fill of each kind; the server draws the same outline colours on the video. */
const KIND_STYLE: Record<ZoneKind, { stroke: string; fill: string }> = {
  watch: { stroke: "#1496aa", fill: "rgba(20, 150, 170, 0.22)" },
  ignore: { stroke: "#5a646e", fill: "rgba(90, 100, 110, 0.38)" },
};

const round = (value: number) => Math.round(Math.min(1, Math.max(0, value)) * 10_000) / 10_000;

/**
 * Draw watch and ignore zones on a still of the camera. Corners are stored as fractions
 * of the picture, so a zone fits the video whatever size it is shown at.
 */
export function ZoneEditor({
  camera,
  onCancel,
  onSaved,
}: {
  camera: Camera;
  onCancel: () => void;
  onSaved: (camera: Camera) => void;
}) {
  const { t } = useI18n();
  const [zones, setZones] = useState<Zone[]>(() => camera.zones.map((z) => ({ ...z, points: [...z.points] })));
  const [selected, setSelected] = useState<number | null>(camera.zones.length > 0 ? 0 : null);
  const [draft, setDraft] = useState<Point[] | null>(null);
  const [dragging, setDragging] = useState<{ zone: number; corner: number } | null>(null);
  const [picture, setPicture] = useState<Picture>("loading");
  const [size, setSize] = useState(FALLBACK_SIZE);
  const [nonce, setNonce] = useState(() => Date.now());
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const svg = useRef<SVGSVGElement>(null);

  const unit = size.width / 100; // handle sizes, in picture pixels
  const label = (zone: Zone, index: number) => zone.name.trim() || t("monitoring.zones.unnamed", { n: formatNumber(index + 1) });

  const pointAt = (event: PointerEvent): Point | null => {
    const box = svg.current?.getBoundingClientRect();
    if (!box || box.width === 0 || box.height === 0) return null;
    return [round((event.clientX - box.left) / box.width), round((event.clientY - box.top) / box.height)];
  };

  const update = (index: number, change: Partial<Zone>) =>
    setZones((all) => all.map((zone, i) => (i === index ? { ...zone, ...change } : zone)));

  const finish = (points: Point[] | null = draft) => {
    if (!points || points.length < 3) return;
    setZones((all) => [...all, { name: "", kind: "watch", points }]);
    setSelected(zones.length);
    setDraft(null);
  };

  const onPicturePointerDown = (event: PointerEvent<SVGSVGElement>) => {
    if (!draft) return;
    const point = pointAt(event);
    if (!point) return;
    const next = [...draft, point];
    if (next.length >= MAX_POINTS) finish(next);
    else setDraft(next);
  };

  const onPointerMove = (event: PointerEvent<SVGSVGElement>) => {
    if (!dragging) return;
    const point = pointAt(event);
    if (!point) return;
    setZones((all) =>
      all.map((zone, i) =>
        i === dragging.zone
          ? { ...zone, points: zone.points.map((p, c) => (c === dragging.corner ? point : p)) }
          : zone,
      ),
    );
  };

  const remove = (index: number) => {
    setZones((all) => all.filter((_, i) => i !== index));
    setSelected(null);
  };

  const save = async () => {
    setError(null);
    setSaving(true);
    try {
      const saved = await apiJson<Camera>(`/api/v1/cameras/${camera.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          zones: zones.map((zone) => ({
            name: zone.name.trim(),
            kind: zone.kind,
            points: zone.points.map(([x, y]) => [round(x), round(y)]),
          })),
        }),
      });
      toast.success(t("monitoring.zones.saved"), { description: saved.name });
      onSaved(saved);
    } catch (err) {
      setError(errorMessage(err));
      setSaving(false);
    }
  };

  return (
    <div className="flex flex-col gap-5">
      {error && <Callout tone="danger">{error}</Callout>}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_280px]">
        <div className="flex min-w-0 flex-col gap-2">
          {/* Picture coordinates never mirror with the page direction. */}
          <div
            dir="ltr"
            className="relative w-full overflow-hidden rounded-lg bg-[#05070d] ring-1 ring-border"
            style={{ aspectRatio: `${size.width} / ${size.height}` }}
          >
            {picture !== "failed" && (
              // A still from the camera: next/image would fetch it without the session cookie.
              // eslint-disable-next-line @next/next/no-img-element
              <img
                key={nonce}
                src={`${apiUrl(`/api/v1/cameras/${camera.id}/snapshot`)}?t=${nonce}`}
                alt={t("monitoring.zones.pictureAlt")}
                className="absolute inset-0 size-full select-none object-fill"
                draggable={false}
                onLoad={(event) => {
                  const image = event.currentTarget;
                  if (image.naturalWidth > 0) setSize({ width: image.naturalWidth, height: image.naturalHeight });
                  setPicture("ready");
                }}
                onError={() => setPicture("failed")}
              />
            )}
            {picture === "failed" && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 p-6 text-center text-xs text-white/60">
                <ImageOff className="size-5" aria-hidden="true" />
                {t("monitoring.zones.noPicture")}
              </div>
            )}
            <svg
              ref={svg}
              viewBox={`0 0 ${size.width} ${size.height}`}
              preserveAspectRatio="none"
              className={cn("absolute inset-0 size-full touch-none", draft ? "cursor-crosshair" : "cursor-default")}
              onPointerDown={onPicturePointerDown}
              onPointerMove={onPointerMove}
              onPointerUp={() => setDragging(null)}
              onPointerCancel={() => setDragging(null)}
              role="presentation"
            >
              {zones.map((zone, index) => {
                const style = KIND_STYLE[zone.kind];
                const active = index === selected && !draft;
                return (
                  <g key={index}>
                    <polygon
                      points={zone.points.map(([x, y]) => `${x * size.width},${y * size.height}`).join(" ")}
                      fill={style.fill}
                      stroke={style.stroke}
                      strokeWidth={active ? unit * 0.6 : unit * 0.3}
                      strokeLinejoin="round"
                      className={cn(!draft && "cursor-pointer")}
                      onPointerDown={(event) => {
                        if (draft) return;
                        event.stopPropagation();
                        setSelected(index);
                      }}
                    />
                    {active &&
                      zone.points.map(([x, y], corner) => (
                        <circle
                          key={corner}
                          cx={x * size.width}
                          cy={y * size.height}
                          r={unit * 1.1}
                          fill="#fff"
                          stroke={style.stroke}
                          strokeWidth={unit * 0.4}
                          className="cursor-grab"
                          onPointerDown={(event) => {
                            event.stopPropagation();
                            event.currentTarget.ownerSVGElement?.setPointerCapture(event.pointerId);
                            setDragging({ zone: index, corner });
                          }}
                        />
                      ))}
                  </g>
                );
              })}
              {draft && draft.length > 0 && (
                <g>
                  <polyline
                    points={draft.map(([x, y]) => `${x * size.width},${y * size.height}`).join(" ")}
                    fill="none"
                    stroke="#ffffff"
                    strokeWidth={unit * 0.4}
                    strokeDasharray={`${unit * 1.5} ${unit}`}
                  />
                  {draft.map(([x, y], corner) => (
                    <circle
                      key={corner}
                      cx={x * size.width}
                      cy={y * size.height}
                      r={corner === 0 && draft.length >= 3 ? unit * 1.6 : unit}
                      fill={corner === 0 ? "#1496aa" : "#fff"}
                      stroke="#05070d"
                      strokeWidth={unit * 0.25}
                      className={cn(corner === 0 && draft.length >= 3 && "cursor-pointer")}
                      onPointerDown={(event) => {
                        if (corner !== 0 || draft.length < 3) return;
                        event.stopPropagation();
                        finish();
                      }}
                    />
                  ))}
                </g>
              )}
            </svg>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
            <p>
              {draft
                ? `${t("monitoring.zones.drawHint")} ${t("monitoring.zones.corners", { count: draft.length })}`
                : selected !== null
                  ? t("monitoring.zones.dragHint")
                  : t("monitoring.zones.description")}
            </p>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setPicture("loading");
                setNonce(Date.now());
              }}
            >
              <RotateCw />
              {t("monitoring.zones.refresh")}
            </Button>
          </div>
        </div>

        <div className="flex flex-col gap-3">
          {draft ? (
            <div className="flex gap-2">
              <Button onClick={() => finish()} disabled={draft.length < 3} className="flex-1">
                <Check />
                {t("monitoring.zones.finish")}
              </Button>
              <Button variant="secondary" onClick={() => setDraft(null)}>
                <X />
                {t("common.actions.cancel")}
              </Button>
            </div>
          ) : (
            <Button
              variant="secondary"
              onClick={() => {
                setSelected(null);
                setDraft([]);
              }}
              disabled={zones.length >= MAX_ZONES}
              title={zones.length >= MAX_ZONES ? t("monitoring.zones.limit", { count: MAX_ZONES }) : undefined}
            >
              <Plus />
              {t("monitoring.zones.add")}
            </Button>
          )}

          {zones.length === 0 ? (
            <p className="rounded-lg border border-dashed border-border p-4 text-center text-sm text-muted-foreground">
              {t("monitoring.zones.empty")}
            </p>
          ) : (
            <ul className="flex max-h-[26rem] flex-col gap-2 overflow-y-auto" aria-label={t("monitoring.zones.list")}>
              {zones.map((zone, index) => {
                const name = label(zone, index);
                const open = index === selected;
                return (
                  <li
                    key={index}
                    className={cn(
                      "rounded-lg border p-3",
                      open ? "border-primary ring-1 ring-primary" : "border-border",
                    )}
                  >
                    <div className="flex items-center gap-2">
                      <span
                        className="size-3 shrink-0 rounded-sm"
                        style={{ background: KIND_STYLE[zone.kind].stroke }}
                        aria-hidden="true"
                      />
                      <button
                        type="button"
                        onClick={() => setSelected(open ? null : index)}
                        aria-expanded={open}
                        className="min-w-0 flex-1 truncate text-start text-sm font-medium"
                      >
                        <bdi>{name}</bdi>
                      </button>
                      <span className="shrink-0 text-xs text-muted-foreground">
                        {t(zone.kind === "watch" ? "monitoring.zones.watch" : "monitoring.zones.ignore")}
                      </span>
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        onClick={() => remove(index)}
                        aria-label={t("monitoring.zones.remove", { name })}
                        title={t("common.actions.remove")}
                      >
                        <Trash2 />
                      </Button>
                    </div>
                    {open && (
                      <div className="mt-3 flex flex-col gap-3">
                        <Field label={t("monitoring.zones.name")}>
                          <Input
                            maxLength={60}
                            placeholder={t("monitoring.zones.namePlaceholder")}
                            value={zone.name}
                            onChange={(e) => update(index, { name: e.target.value })}
                          />
                        </Field>
                        <div className="flex flex-col gap-1.5">
                          <Segmented
                            size="sm"
                            label={t("monitoring.zones.kind")}
                            value={zone.kind}
                            onChange={(kind) => update(index, { kind })}
                            options={[
                              {
                                value: "watch",
                                label: t("monitoring.zones.watch"),
                                icon: <ScanEye className="size-3.5" />,
                              },
                              {
                                value: "ignore",
                                label: t("monitoring.zones.ignore"),
                                icon: <EyeOff className="size-3.5" />,
                              },
                            ]}
                          />
                          <p className="text-xs text-muted-foreground">
                            {t(zone.kind === "watch" ? "monitoring.zones.watchHint" : "monitoring.zones.ignoreHint")}
                          </p>
                        </div>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>

      <DialogFormFooter>
        <Button variant="secondary" onClick={onCancel} disabled={saving}>
          {t("common.actions.cancel")}
        </Button>
        <Button onClick={() => void save()} loading={saving} disabled={draft !== null}>
          {t("monitoring.zones.save")}
        </Button>
      </DialogFormFooter>
    </div>
  );
}
