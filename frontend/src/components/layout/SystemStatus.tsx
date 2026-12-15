"use client";

import { Activity, Camera, Cpu, Database } from "lucide-react";

import { Popover } from "@/components/ui/popover";
import { type MessageKeys, type Translate, useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import type { ComponentHealth, Readiness } from "@/lib/types";

const COMPONENTS: { key: string; label: MessageKeys; icon: typeof Database }[] = [
  { key: "database", label: "shell.status.database", icon: Database },
  { key: "model", label: "shell.status.model", icon: Cpu },
  { key: "camera", label: "shell.status.camera", icon: Camera },
];

const DOT: Record<ComponentHealth["status"] | "unknown", string> = {
  ok: "bg-success",
  degraded: "bg-warning",
  down: "bg-danger",
  disabled: "bg-subtle-foreground",
  unknown: "bg-subtle-foreground",
};

const SUMMARY = {
  ok: { label: "shell.status.summary.ok", tone: "text-success" },
  degraded: { label: "shell.status.summary.degraded", tone: "text-warning" },
  down: { label: "shell.status.summary.down", tone: "text-danger" },
  unreachable: { label: "shell.status.summary.unreachable", tone: "text-danger" },
  loading: { label: "shell.status.summary.loading", tone: "text-muted-foreground" },
} as const;

/** Top-bar health indicator with per-component detail (from `/health/ready`). */
export function SystemStatus({ health, error }: { health: Readiness | undefined; error: string | null }) {
  const { t } = useI18n();
  const overall = health?.status ?? (error ? "unreachable" : "loading");
  const summary = SUMMARY[overall];
  const dot = overall === "ok" ? DOT.ok : overall === "degraded" ? DOT.degraded : overall === "loading" ? DOT.unknown : DOT.down;

  return (
    <Popover
      className="w-72"
      trigger={(props) => (
        <button
          type="button"
          {...props}
          className="hidden h-8 items-center gap-2 rounded-full border border-border bg-surface px-3 text-xs font-medium text-muted-foreground shadow-card transition-colors hover:text-foreground sm:inline-flex"
        >
          <span className="relative flex size-2">
            {overall === "ok" && (
              <span className={cn("absolute inset-0 animate-live-ping rounded-full opacity-60", dot)} />
            )}
            <span className={cn("relative size-2 rounded-full", dot)} />
          </span>
          {t(summary.label)}
        </button>
      )}
    >
      <div className="px-2.5 pt-2 pb-1.5">
        <p className="flex items-center gap-2 text-sm font-semibold">
          <Activity className="size-4 text-muted-foreground" aria-hidden="true" />
          {t("shell.status.title")}
        </p>
        <p className={cn("mt-0.5 text-xs", summary.tone)}>
          {t(summary.label)}
          {health && <span className="text-muted-foreground"> · v{health.version}</span>}
        </p>
      </div>
      <ul className="mt-1 border-t border-border pt-1">
        {COMPONENTS.map(({ key, label, icon: Icon }) => {
          const component = health?.components[key];
          const status = component?.status ?? "unknown";
          return (
            <li key={key} className="flex items-start gap-2.5 rounded-lg px-2.5 py-2">
              <Icon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <p className="text-sm">{t(label)}</p>
                <p className="truncate text-xs text-muted-foreground">
                  {component ? statusText(t, status) : error ?? t("shell.status.component.unknown")}
                  {/* Technical detail from the server (schema, fps, errors) is not translated. */}
                  {component?.detail && (
                    <>
                      {" · "}
                      <bdi dir="ltr">{component.detail}</bdi>
                    </>
                  )}
                </p>
              </div>
              <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", DOT[status])} aria-label={statusText(t, status)} />
            </li>
          );
        })}
      </ul>
    </Popover>
  );
}

function statusText(t: Translate, status: ComponentHealth["status"] | "unknown"): string {
  return t(`shell.status.component.${status}`);
}
