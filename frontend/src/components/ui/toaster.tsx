"use client";

import { Toaster as Sonner } from "sonner";

import { useI18n } from "@/i18n";
import { useTheme } from "@/lib/theme";

/** Toast notifications (`import { toast } from "sonner"`), following the app theme. */
export function Toaster() {
  const { resolved } = useTheme();
  const { dir } = useI18n();
  return (
    <Sonner
      theme={resolved}
      dir={dir}
      // The inline-end corner: bottom right in English, bottom left in Urdu.
      position={dir === "rtl" ? "bottom-left" : "bottom-right"}
      closeButton
      richColors
      toastOptions={{
        style: { fontFamily: "var(--font-sans)" },
      }}
    />
  );
}
