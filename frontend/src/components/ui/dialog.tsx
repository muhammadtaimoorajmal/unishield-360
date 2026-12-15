"use client";

import { X } from "lucide-react";
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";

import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";

import { Button } from "./button";

type DialogProps = {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  description?: ReactNode;
  children?: ReactNode;
  /** Action buttons, right-aligned at the bottom. */
  footer?: ReactNode;
  size?: "sm" | "md" | "lg" | "xl";
  className?: string;
};

const SIZES = { sm: "max-w-md", md: "max-w-lg", lg: "max-w-2xl", xl: "max-w-5xl" };

/**
 * Modal dialog on the native <dialog> element: focus is trapped and restored by the
 * browser, Escape closes it, and the rest of the page is inert while it is open.
 */
export function Dialog({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  size = "md",
  className,
}: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const { t } = useI18n();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        // A click on the backdrop lands on the <dialog> element itself.
        if (event.target === event.currentTarget) onClose();
      }}
      className={cn(
        "m-auto w-[calc(100%-2rem)] overflow-hidden rounded-2xl border border-border bg-surface p-0 text-foreground shadow-overlay backdrop:bg-black/50 backdrop:backdrop-blur-[2px] open:animate-scale-in",
        SIZES[size],
        className,
      )}
    >
      {open && (
        <div className="flex max-h-[min(85vh,900px)] flex-col">
          <header className="flex shrink-0 items-start justify-between gap-4 px-6 pt-5 pb-4">
            <div className="min-w-0">
              <h2 className="text-base font-semibold tracking-tight">{title}</h2>
              {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
            </div>
            <Button variant="ghost" size="icon-sm" onClick={onClose} aria-label={t("common.actions.close")} className="-me-2">
              <X />
            </Button>
          </header>
          {children && <div className="scrollbar-thin min-h-0 flex-1 overflow-y-auto px-6 pb-5">{children}</div>}
          {footer && (
            <footer className="flex shrink-0 flex-wrap items-center justify-end gap-2 border-t border-border bg-surface-muted/60 px-6 py-3.5">
              {footer}
            </footer>
          )}
        </div>
      )}
    </dialog>
  );
}

/**
 * Action bar for a dialog whose buttons live inside its own <form> (so the submit button
 * and the form's state stay together). It sticks to the bottom of the scrolling dialog
 * body; the negative offsets cancel the body's padding so no content shows beneath it.
 */
export function DialogFormFooter({ children }: { children: ReactNode }) {
  return (
    <div className="sticky -bottom-5 z-10 -mx-6 -mb-5 flex flex-wrap items-center justify-end gap-2 border-t border-border bg-surface px-6 py-3.5">
      {children}
    </div>
  );
}

type ConfirmOptions = {
  title: ReactNode;
  description?: ReactNode;
  confirmLabel?: string;
  tone?: "primary" | "danger";
};

type PendingConfirm = ConfirmOptions & { resolve: (confirmed: boolean) => void };

/**
 * Promise-based confirmation, replacing `window.confirm`:
 *
 *     const [confirm, confirmDialog] = useConfirm();
 *     if (await confirm({ title: "Delete course?", tone: "danger" })) { ... }
 *     return <>{...}{confirmDialog}</>;
 */
export function useConfirm(): [(options: ConfirmOptions) => Promise<boolean>, ReactNode] {
  const [pending, setPending] = useState<PendingConfirm | null>(null);
  const { t } = useI18n();

  const confirm = useCallback(
    (options: ConfirmOptions) =>
      new Promise<boolean>((resolve) => {
        setPending({ ...options, resolve });
      }),
    [],
  );

  const settle = (confirmed: boolean) => {
    pending?.resolve(confirmed);
    setPending(null);
  };

  const element = (
    <Dialog
      open={pending !== null}
      onClose={() => settle(false)}
      size="sm"
      title={pending?.title}
      description={pending?.description}
      footer={
        <>
          <Button variant="secondary" onClick={() => settle(false)}>
            {t("common.actions.cancel")}
          </Button>
          <Button variant={pending?.tone === "danger" ? "danger" : "primary"} onClick={() => settle(true)} autoFocus>
            {pending?.confirmLabel ?? t("common.actions.confirm")}
          </Button>
        </>
      }
    />
  );

  return [confirm, element];
}
