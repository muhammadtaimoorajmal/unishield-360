"use client";

import { Activity, Camera, Cpu, Database } from "lucide-react";

import { Popover } from "@/components/ui/popover";
import { cn } from "@/lib/cn";
import type { ComponentHealth, Readiness } from "@/lib/types";

const COMPONENTS: { key: string; label: string; icon: typeof Database }[] = [
  { key: "database", label: "Database", icon: Database },
  { key: "model", label: "Detection model", icon: Cpu },
  { key: "camera", label: "Camera pipeline", icon: Camera },
];

const DOT: Record<ComponentHealth["status"] | "unknown", string> = {
  ok: "bg-success",
  degraded: "bg-warning",
  down: "bg-danger",
  disabled: "bg-subtle-foreground",
  unknown: "bg-subtle-foreground",
};

const SUMMARY = {
  ok: { label: "All systems normal", tone: "text-success" },
  degraded: { label: "Degraded", tone: "text-warning" },
  down: { label: "Service down", tone: "text-danger" },
  unreachable: { label: "Server unreachable", tone: "text-danger" },
  loading: { label: "Checking…", tone: "text-muted-foreground" },
} as const;

/** Top-bar health indicator with per-component detail (from `/health/ready`). */
export function SystemStatus({ health, error }: { health: Readiness | undefined; error: string | null }) {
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
          {summary.label}
        </button>
      )}
    >
      <div className="px-2.5 pt-2 pb-1.5">
        <p className="flex items-center gap-2 text-sm font-semibold">
          <Activity className="size-4 text-muted-foreground" aria-hidden="true" />
          System status
        </p>
        <p className={cn("mt-0.5 text-xs", summary.tone)}>
          {summary.label}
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
                <p className="text-sm">{label}</p>
                <p className="truncate text-xs text-muted-foreground">
                  {component ? component.detail ?? statusText(status) : error ?? "Unknown"}
                </p>
              </div>
              <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", DOT[status])} aria-label={statusText(status)} />
            </li>
          );
        })}
      </ul>
    </Popover>
  );
}

function statusText(status: ComponentHealth["status"] | "unknown"): string {
  return { ok: "Operational", degraded: "Degraded", down: "Down", disabled: "Disabled", unknown: "Unknown" }[status];
}
