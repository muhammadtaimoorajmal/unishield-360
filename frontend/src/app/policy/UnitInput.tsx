"use client";

import type { ComponentProps } from "react";

import { Input } from "@/components/ui/form";

/**
 * A number input followed by its unit ("5 minutes"). Inside a `Field`, the label,
 * hint and error are linked to the input itself (Field passes them to its child).
 */
export function UnitInput({ unit, className, ...props }: ComponentProps<typeof Input> & { unit: string }) {
  return (
    <div className="flex items-center gap-2">
      <Input type="number" dir="ltr" className={className ?? "w-28 tabular"} {...props} />
      <span className="text-sm text-muted-foreground">{unit}</span>
    </div>
  );
}
