"use client";

import { TriangleExclamationPoint, LoaderCircle, RotateCw } from "lucide-react";
import type { ComponentProps, ReactNode } from "react";

import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";

import { Button } from "./button";

export function Spinner({ className, label }: { className?: string; label?: string }) {
  const { t } = useI18n();
  return (
    <LoaderCircle
      className={cn("size-5 animate-spin text-muted-foreground", className)}
      role="status"
      aria-label={label ?? t("common.state.loading")}
    />
  );
}

/** Placeholder block shown while content loads. */
export function Skeleton({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "animate-shimmer rounded-md bg-[linear-gradient(90deg,var(--surface-muted)_0%,var(--surface-sunken)_50%,var(--surface-muted)_100%)] bg-[length:200%_100%]",
        className,
      )}
      {...props}
    />
  );
}

type EmptyStateProps = {
  icon?: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
};

export function EmptyState({ icon, title, description, action, className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-xl border border-dashed border-border-strong/70 px-6 py-12 text-center",
        className,
      )}
    >
      {icon && (
        <div className="mb-4 grid size-11 place-items-center rounded-xl bg-surface-muted text-muted-foreground ring-1 ring-border [&_svg]:size-5">
          {icon}
        </div>
      )}
      <p className="text-sm font-semibold">{title}</p>
      {description && <p className="mt-1 max-w-sm text-sm text-muted-foreground">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

type ErrorStateProps = { message: string; onRetry?: () => void; className?: string };

export function ErrorState({ message, onRetry, className }: ErrorStateProps) {
  const { t } = useI18n();
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col items-center justify-center gap-3 rounded-xl border border-danger/25 bg-danger/5 px-6 py-10 text-center",
        className,
      )}
    >
      <TriangleExclamationPoint className="size-6 text-danger" aria-hidden="true" />
      <p className="max-w-md text-sm text-foreground">{message}</p>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          <RotateCw />
          {t("common.actions.tryAgain")}
        </Button>
      )}
    </div>
  );
}

/** Inline notice, e.g. an explanation above a form. */
export function Callout({
  tone = "info",
  icon,
  title,
  children,
  className,
}: {
  tone?: "info" | "warning" | "danger" | "success";
  icon?: ReactNode;
  title?: ReactNode;
  children?: ReactNode;
  className?: string;
}) {
  const tones = {
    info: "border-info/25 bg-info/6 [&>svg]:text-info",
    warning: "border-warning/35 bg-warning/8 [&>svg]:text-warning",
    danger: "border-danger/25 bg-danger/6 [&>svg]:text-danger",
    success: "border-success/25 bg-success/6 [&>svg]:text-success",
  };
  return (
    <div className={cn("flex gap-3 rounded-lg border px-4 py-3 text-sm [&>svg]:mt-0.5 [&>svg]:size-4 [&>svg]:shrink-0", tones[tone], className)}>
      {icon}
      <div className="min-w-0">
        {title && <p className="font-medium">{title}</p>}
        {children && <div className={cn("text-muted-foreground", title && "mt-0.5")}>{children}</div>}
      </div>
    </div>
  );
}
