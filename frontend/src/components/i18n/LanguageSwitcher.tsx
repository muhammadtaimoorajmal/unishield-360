"use client";

import { Languages } from "lucide-react";

import { useAuth } from "@/components/auth/AuthProvider";
import { LOCALES, LOCALE_INFO, useI18n } from "@/i18n";
import { cn } from "@/lib/cn";

/**
 * English / اردو choice. Each language is named in its own script, so it can be found
 * whichever language is on screen. Signed in, the choice is saved to the account.
 */
export function LanguageSwitcher({ className, variant = "segmented" }: { className?: string; variant?: "segmented" | "compact" }) {
  const { locale, t } = useI18n();
  const { changeLocale } = useAuth();

  if (variant === "compact") {
    const other = LOCALES.find((value) => value !== locale) ?? "en";
    return (
      <button
        type="button"
        onClick={() => changeLocale(other)}
        lang={other}
        className={cn(
          "inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 text-[13px] font-medium text-muted-foreground shadow-card transition-colors hover:text-foreground",
          className,
        )}
        aria-label={`${t("language.choose")}: ${LOCALE_INFO[other].name}`}
      >
        <Languages className="size-4" aria-hidden="true" />
        {LOCALE_INFO[other].name}
      </button>
    );
  }

  return (
    <div
      role="radiogroup"
      aria-label={t("language.label")}
      className={cn("grid grid-cols-2 gap-1 rounded-lg bg-surface-sunken p-0.5 ring-1 ring-border ring-inset", className)}
    >
      {LOCALES.map((value) => (
        <button
          key={value}
          type="button"
          role="radio"
          aria-checked={locale === value}
          lang={value}
          onClick={() => changeLocale(value)}
          className={cn(
            "flex h-7 items-center justify-center rounded-md text-xs font-medium transition-colors",
            locale === value
              ? "bg-surface text-foreground shadow-card ring-1 ring-border"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          {LOCALE_INFO[value].name}
        </button>
      ))}
    </div>
  );
}
