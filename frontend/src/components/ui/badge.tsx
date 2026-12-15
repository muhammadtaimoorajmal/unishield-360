import { type VariantProps, cva } from "class-variance-authority";
import type { ComponentProps } from "react";

import { cn } from "@/lib/cn";

export const badgeVariants = cva(
  "inline-flex items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-medium [&_svg]:size-3.5 [&_svg]:shrink-0",
  {
    variants: {
      tone: {
        neutral: "bg-surface-muted text-muted-foreground ring-1 ring-border ring-inset",
        primary: "bg-primary/10 text-primary",
        success: "bg-success/12 text-success",
        warning: "bg-warning/15 text-[color-mix(in_oklch,var(--warning)_75%,var(--foreground))]",
        danger: "bg-danger/10 text-danger",
        info: "bg-info/12 text-info",
        mixing: "bg-mixing/12 text-mixing",
        uniform: "bg-uniform/15 text-[color-mix(in_oklch,var(--uniform)_80%,var(--foreground))]",
      },
    },
    defaultVariants: { tone: "neutral" },
  },
);

export type BadgeTone = NonNullable<VariantProps<typeof badgeVariants>["tone"]>;

type BadgeProps = ComponentProps<"span"> &
  VariantProps<typeof badgeVariants> & {
    /** Leading coloured dot. */
    dot?: boolean;
  };

export function Badge({ className, tone, dot = false, children, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ tone }), className)} {...props}>
      {dot && <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />}
      {children}
    </span>
  );
}
