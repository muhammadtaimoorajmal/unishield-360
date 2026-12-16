"use client";

import { ImageOff, VideoOff } from "lucide-react";
import { type ReactNode, useState } from "react";

import { useI18n } from "@/i18n";
import { apiUrl } from "@/lib/api";
import { cn } from "@/lib/cn";

function Placeholder({
  className,
  icon,
  children,
}: {
  className?: string;
  icon: ReactNode;
  children: ReactNode;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-2 bg-surface-sunken p-2 text-center text-xs text-muted-foreground",
        className,
      )}
    >
      {icon}
      {children}
    </div>
  );
}

/**
 * An evidence snapshot. Loaded straight from the API with the session cookie
 * (next/image would fetch it on the server, without the user's session).
 * ``deleted`` says the retention policy removed it, rather than that there was none.
 */
export function EvidenceImage({
  url,
  alt,
  className,
  deleted = false,
}: {
  url: string | null;
  alt: string;
  className?: string;
  deleted?: boolean;
}) {
  const { t } = useI18n();
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const failed = url !== null && failedUrl === url;

  if (!url || failed) {
    const text = deleted ? "common.evidence.deleted" : url ? "common.evidence.unavailable" : "common.evidence.none";
    return (
      <Placeholder className={className} icon={<ImageOff className="size-5" aria-hidden="true" />}>
        {t(text)}
      </Placeholder>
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

/**
 * An event's clip: a few seconds before and after it, looping without sound, with
 * the snapshot shown until it plays. Streamed from the API with the session cookie.
 */
export function EvidenceClip({
  url,
  poster,
  label,
  className,
}: {
  url: string;
  poster: string | null;
  label: string;
  className?: string;
}) {
  const { t } = useI18n();
  const [failedUrl, setFailedUrl] = useState<string | null>(null);

  if (failedUrl === url) {
    return (
      <Placeholder className={className} icon={<VideoOff className="size-5" aria-hidden="true" />}>
        {t("common.evidence.clipFailed")}
      </Placeholder>
    );
  }

  return (
    <video
      key={url}
      src={apiUrl(url)}
      poster={poster ? apiUrl(poster) : undefined}
      aria-label={label}
      controls
      autoPlay
      muted
      loop
      playsInline
      preload="metadata"
      onError={() => setFailedUrl(url)}
      className={cn("bg-black", className)}
    />
  );
}
