import { Compass } from "lucide-react";

import { ButtonLink } from "@/components/ui/button";

export default function NotFound() {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center py-24 text-center">
      <span className="grid size-12 place-items-center rounded-xl bg-surface-muted ring-1 ring-border">
        <Compass className="size-5 text-muted-foreground" aria-hidden="true" />
      </span>
      <p className="mt-5 font-mono text-sm text-muted-foreground">404</p>
      <h1 className="mt-1 text-xl font-semibold tracking-tight">This page does not exist</h1>
      <p className="mt-1.5 text-sm text-muted-foreground">Check the address, or go back to the dashboard.</p>
      <ButtonLink href="/" variant="secondary" className="mt-6">
        Back to dashboard
      </ButtonLink>
    </div>
  );
}
