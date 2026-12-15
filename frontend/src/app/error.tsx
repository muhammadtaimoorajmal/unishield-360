"use client";

import { RotateCw, TriangleExclamationPoint } from "lucide-react";
import { useEffect } from "react";

import { Button, ButtonLink } from "@/components/ui/button";
import { useI18n } from "@/i18n";

/** Shown when a page fails to render; the rest of the app keeps working. */
export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  const { t } = useI18n();
  useEffect(() => {
    console.error(error);
  }, [error]);

  const digest = error instanceof Error && "digest" in error ? String(error.digest) : null;

  return (
    <div className="mx-auto flex max-w-md flex-col items-center py-24 text-center">
      <span className="grid size-12 place-items-center rounded-xl bg-danger/10 ring-1 ring-danger/20">
        <TriangleExclamationPoint className="size-5 text-danger" aria-hidden="true" />
      </span>
      <h1 className="mt-5 text-xl font-semibold tracking-tight">{t("shell.error.title")}</h1>
      <p className="mt-1.5 text-sm text-muted-foreground">
        {t("shell.error.text")}
      </p>
      {digest && <p className="mt-2 font-mono text-xs text-muted-foreground">{t("shell.error.reference", { digest })}</p>}
      <div className="mt-6 flex gap-2">
        <Button onClick={() => retry()}>
          <RotateCw />
          {t("common.actions.tryAgain")}
        </Button>
        <ButtonLink href="/" variant="secondary">
          {t("shell.nav.dashboard")}
        </ButtonLink>
      </div>
    </div>
  );
}
