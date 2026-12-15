"use client";

import { ImageOff } from "lucide-react";
import { useState } from "react";

import { useI18n } from "@/i18n";
import { apiUrl } from "@/lib/api";
import { cn } from "@/lib/cn";

/**
 * An evidence snapshot. Loaded straight from the API with the session cookie
 * (next/image would fetch it on the server, without the user's session).
 */
export function EvidenceImage({
  url,
  alt,
  className,
}: {
  url: string | null;
  alt: string;
  className?: string;
}) {
  const { t } = useI18n();
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const failed = url !== null && failedUrl === url;

  if (!url || failed) {
    return (
      <div
        className={cn(
          "flex flex-col items-center justify-center gap-2 bg-surface-sunken text-xs text-muted-foreground",
          className,
        )}
      >
        <ImageOff className="size-5" aria-hidden="true" />
        {t(url ? "common.evidence.unavailable" : "common.evidence.none")}
      </div>
    );
  }

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={apiUrl(url)}
      alt={alt}
      loading="lazy"
      decoding="async"
      onError={() => setFailedUrl(url)}
      className={cn("bg-surface-sunken object-cover", className)}
    />
  );
}
