"use client";

import { Compass } from "lucide-react";

import { ButtonLink } from "@/components/ui/button";
import { useI18n } from "@/i18n";

export default function NotFound() {
  const { t } = useI18n();
  return (
    <div className="mx-auto flex max-w-md flex-col items-center py-24 text-center">
      <span className="grid size-12 place-items-center rounded-xl bg-surface-muted ring-1 ring-border">
        <Compass className="size-5 text-muted-foreground" aria-hidden="true" />
      </span>
      <p className="mt-5 font-mono text-sm text-muted-foreground">404</p>
      <h1 className="mt-1 text-xl font-semibold tracking-tight">{t("shell.notFound.title")}</h1>
      <p className="mt-1.5 text-sm text-muted-foreground">{t("shell.notFound.text")}</p>
      <ButtonLink href="/" variant="secondary" className="mt-6">
        {t("common.actions.backToDashboard")}
      </ButtonLink>
    </div>
  );
}
