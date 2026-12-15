"use client";

import { Toaster as Sonner } from "sonner";

import { useTheme } from "@/lib/theme";

/** Toast notifications (`import { toast } from "sonner"`), following the app theme. */
export function Toaster() {
  const { resolved } = useTheme();
  return (
    <Sonner
      theme={resolved}
      position="bottom-right"
      closeButton
      richColors
      toastOptions={{
        style: { fontFamily: "var(--font-sans)" },
      }}
    />
  );
}
