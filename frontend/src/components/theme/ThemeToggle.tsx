"use client";

import { Monitor, Moon, Sun } from "lucide-react";

import { Button } from "@/components/ui/button";
import { type ThemePreference, setThemePreference, useTheme } from "@/lib/theme";

const NEXT: Record<ThemePreference, ThemePreference> = { light: "dark", dark: "system", system: "light" };
const LABEL: Record<ThemePreference, string> = { light: "Light", dark: "Dark", system: "System" };

/** Cycles light → dark → system. */
export function ThemeToggle({ className }: { className?: string }) {
  const { preference } = useTheme();
  const Icon = preference === "light" ? Sun : preference === "dark" ? Moon : Monitor;
  const next = NEXT[preference];
  return (
    <Button
      variant="ghost"
      size="icon"
      className={className}
      onClick={() => setThemePreference(next)}
      aria-label={`Theme: ${LABEL[preference]}. Switch to ${LABEL[next]}`}
      title={`Theme: ${LABEL[preference]}`}
    >
      <Icon />
    </Button>
  );
}
