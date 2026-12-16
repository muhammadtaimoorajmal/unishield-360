"use client";

import { FileVideo, FlipHorizontal2, Power, Radio, Shirt, UsersRound, Webcam } from "lucide-react";
import { type FormEvent, type ReactNode, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { DialogFormFooter } from "@/components/ui/dialog";
import { Callout } from "@/components/ui/feedback";
import { Field, Input } from "@/components/ui/form";
import { Segmented } from "@/components/ui/segmented";
import { useI18n } from "@/i18n";
import { apiJson, errorMessage } from "@/lib/api";
import type { Camera, CameraKind } from "@/lib/types";

/** Most webcams and fixed CCTV lenses see about 70° across. */
const DEFAULT_FOV = 70;
/** The campus policy: a man and a woman within 5 m of each other. */
const DEFAULT_DISTANCE = 5;
const MASK = "***";

type FormState = {
  name: string;
  location: string;
  kind: CameraKind;
  /** One source per kind, so switching back and forth keeps what was typed. */
  sources: Record<CameraKind, string>;
  hfov: string;
  mirror: boolean;
  enabled: boolean;
  mixing: boolean;
  uniform: boolean;
  distance: string;
  scale: string;
};

function initialState(camera: Camera | null): FormState {
  const kind = camera?.kind ?? "webcam";
  const sources: Record<CameraKind, string> = { webcam: "0", stream: "", file: "" };
  if (camera) sources[kind] = camera.source;
  return {
    name: camera?.name ?? "",
    location: camera?.location ?? "",
    kind,
    sources,
    hfov: String(camera?.hfov_deg ?? DEFAULT_FOV),
    // New webcams face the people they film, so they are mirrored like a video call.
    mirror: camera?.mirror ?? true,
    enabled: camera?.enabled ?? true,
    mixing: camera?.mixing_enabled ?? true,
    uniform: camera?.uniform_enabled ?? true,
    distance: String(camera?.mixing_distance_m ?? DEFAULT_DISTANCE),
    scale: String(camera?.distance_scale ?? 1),
  };
}

export function CameraForm({
  camera,
  onCancel,
  onSaved,
}: {
  camera: Camera | null;
  onCancel: () => void;
  onSaved: (camera: Camera) => void;
}) {
  const { t } = useI18n();
  const [form, setForm] = useState<FormState>(() => initialState(camera));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }));
  const setSource = (value: string) => setForm((f) => ({ ...f, sources: { ...f.sources, [f.kind]: value } }));

  const source = form.sources[form.kind];
  const keepsPassword = camera !== null && form.kind === "stream" && source.includes(MASK);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setSaving(true);
    const body = {
      name: form.name.trim(),
      location: form.location.trim() || null,
      source: source.trim(),
      hfov_deg: Number(form.hfov),
      mirror: form.mirror,
      enabled: form.enabled,
      mixing_enabled: form.mixing,
      uniform_enabled: form.uniform,
      mixing_distance_m: Number(form.distance),
      distance_scale: Number(form.scale),
    };
    try {
      const saved = await apiJson<Camera>(camera ? `/api/v1/cameras/${camera.id}` : "/api/v1/cameras", {
        method: camera ? "PATCH" : "POST",
        body: JSON.stringify(body),
      });
      toast.success(camera ? t("monitoring.cameras.updated") : t("monitoring.cameras.created"), {
        description: saved.name,
      });
      onSaved(saved);
    } catch (err) {
      setError(errorMessage(err));
      setSaving(false);
    }
  };

  return (
    <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-5">
      {error && <Callout tone="danger">{error}</Callout>}

      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("monitoring.editor.name")}>
          <Input
            required
            maxLength={120}
            placeholder={t("monitoring.editor.namePlaceholder")}
            value={form.name}
            onChange={(e) => set("name", e.target.value)}
          />
        </Field>
        <Field label={t("monitoring.editor.location")} aside={t("common.state.optional")}>
          <Input
            maxLength={120}
            placeholder={t("monitoring.editor.locationPlaceholder")}
            value={form.location}
            onChange={(e) => set("location", e.target.value)}
          />
        </Field>
      </div>

      <div className="flex flex-col gap-3 rounded-lg border border-border p-4">
        <p className="text-sm font-medium">{t("monitoring.editor.kind")}</p>
        <Segmented
          label={t("monitoring.editor.kind")}
          value={form.kind}
          onChange={(kind) => set("kind", kind)}
          options={[
            { value: "webcam", label: t("monitoring.kind.webcam"), icon: <Webcam className="size-4" /> },
            { value: "stream", label: t("monitoring.kind.stream"), icon: <Radio className="size-4" /> },
            { value: "file", label: t("monitoring.kind.file"), icon: <FileVideo className="size-4" /> },
          ]}
        />
        {form.kind === "webcam" && (
          <Field label={t("monitoring.editor.webcam")} hint={t("monitoring.editor.webcamHint")}>
            <Input
              required
              type="number"
              min={0}
              max={99}
              step={1}
              dir="ltr"
              className="w-28 font-mono"
              value={source}
              onChange={(e) => setSource(e.target.value)}
            />
          </Field>
        )}
        {form.kind === "stream" && (
          <Field
            label={t("monitoring.editor.stream")}
            hint={keepsPassword ? `${t("monitoring.editor.streamKeep")} ${t("monitoring.editor.streamHint")}` : t("monitoring.editor.streamHint")}
          >
            <Input
              required
              type="text"
              inputMode="url"
              dir="ltr"
              autoComplete="off"
              spellCheck={false}
              maxLength={1024}
              pattern="^[A-Za-z][A-Za-z0-9+.\-]*://.+"
              placeholder="rtsp://192.168.1.50:554/stream1"
              className="font-mono"
              value={source}
              onChange={(e) => setSource(e.target.value)}
            />
          </Field>
        )}
        {form.kind === "file" && (
          <Field label={t("monitoring.editor.file")} hint={t("monitoring.editor.fileHint")}>
            <Input
              required
              dir="ltr"
              autoComplete="off"
              spellCheck={false}
              maxLength={1024}
              placeholder="videos/main-gate.mp4"
              className="font-mono"
              value={source}
              onChange={(e) => setSource(e.target.value)}
            />
          </Field>
        )}
      </div>

      <Field label={t("monitoring.editor.fov")} hint={t("monitoring.editor.fovHint")}>
        <div className="flex items-center gap-2">
          <Input
            required
            type="number"
            min={10}
            max={170}
            step={1}
            dir="ltr"
            className="w-28 tabular"
            value={form.hfov}
            onChange={(e) => set("hfov", e.target.value)}
          />
          <span className="text-sm text-muted-foreground">{t("monitoring.editor.degrees")}</span>
        </div>
      </Field>

      <div className="grid gap-3 sm:grid-cols-2">
        <Toggle
          icon={<FlipHorizontal2 className="size-4 text-muted-foreground" aria-hidden="true" />}
          label={t("monitoring.editor.mirror")}
          hint={t("monitoring.editor.mirrorHint")}
          checked={form.mirror}
          onChange={(value) => set("mirror", value)}
        />
        <Toggle
          icon={<Power className="size-4 text-muted-foreground" aria-hidden="true" />}
          label={t("monitoring.editor.enabled")}
          hint={t("monitoring.editor.enabledHint")}
          checked={form.enabled}
          onChange={(value) => set("enabled", value)}
        />
      </div>

      <fieldset className="flex flex-col gap-4 rounded-lg border border-border p-4">
        <legend className="px-1 text-sm font-medium">{t("monitoring.editor.rules")}</legend>
        <p className="-mt-2 text-xs text-muted-foreground">{t("monitoring.editor.rulesHint")}</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <Toggle
            icon={<UsersRound className="size-4 text-mixing" aria-hidden="true" />}
            label={t("monitoring.editor.mixing")}
            hint={t("monitoring.editor.mixingHint")}
            checked={form.mixing}
            onChange={(value) => set("mixing", value)}
          />
          <Toggle
            icon={<Shirt className="size-4 text-uniform" aria-hidden="true" />}
            label={t("monitoring.editor.uniform")}
            hint={t("monitoring.editor.uniformHint")}
            checked={form.uniform}
            onChange={(value) => set("uniform", value)}
          />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t("monitoring.editor.distance")} hint={t("monitoring.editor.distanceHint")}>
            <div className="flex items-center gap-2">
              <Input
                required
                type="number"
                min={0.5}
                max={50}
                step={0.1}
                dir="ltr"
                className="w-28 tabular"
                disabled={!form.mixing}
                value={form.distance}
                onChange={(e) => set("distance", e.target.value)}
              />
              <span className="text-sm text-muted-foreground">{t("monitoring.editor.metres")}</span>
            </div>
          </Field>
          <Field label={t("monitoring.editor.scale")} hint={t("monitoring.editor.scaleHint")}>
            <div className="flex items-center gap-2">
              <Input
                required
                type="number"
                min={0.25}
                max={4}
                step={0.01}
                dir="ltr"
                className="w-28 tabular"
                value={form.scale}
                onChange={(e) => set("scale", e.target.value)}
              />
              <span className="text-sm text-muted-foreground">{t("monitoring.editor.times")}</span>
            </div>
          </Field>
        </div>
      </fieldset>

      <DialogFormFooter>
        <Button variant="secondary" onClick={onCancel} disabled={saving}>
          {t("common.actions.cancel")}
        </Button>
        <Button type="submit" loading={saving}>
          {camera ? t("common.actions.saveChanges") : t("monitoring.editor.save")}
        </Button>
      </DialogFormFooter>
    </form>
  );
}

function Toggle({
  icon,
  label,
  hint,
  checked,
  onChange,
}: {
  icon: ReactNode;
  label: string;
  hint: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex items-start gap-3 rounded-lg border border-border p-4">
      <input
        type="checkbox"
        className="mt-0.5 size-4 accent-[var(--primary)]"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>
        <span className="flex items-center gap-2 text-sm font-medium">
          {icon}
          {label}
        </span>
        <span className="mt-0.5 block text-xs text-muted-foreground">{hint}</span>
      </span>
    </label>
  );
}
