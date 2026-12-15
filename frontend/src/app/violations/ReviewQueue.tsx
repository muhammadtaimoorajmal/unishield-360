"use client";

import { Ban, Camera, Check, Clock, Gauge, Maximize2, RotateCcw, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { EvidenceImage } from "@/components/events/EvidenceImage";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { DetailRow, PageHeader } from "@/components/ui/display";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Segmented } from "@/components/ui/segmented";
import { apiJson, errorMessage } from "@/lib/api";
import { notifyEventsChanged } from "@/lib/events";
import { formatDateTime, timeAgo } from "@/lib/format";
import { EVENT_STATUS, EVENT_TYPE, confidenceLabel } from "@/lib/labels";
import type { Violation, ViolationStatus, ViolationType } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

type StatusFilter = ViolationStatus | "all";
type TypeFilter = ViolationType | "all";

const STATUS_OPTIONS = [
  { value: "pending", label: "Awaiting review" },
  { value: "confirmed", label: "Confirmed" },
  { value: "dismissed", label: "Dismissed" },
  { value: "all", label: "All" },
] as const;

const TYPE_OPTIONS = [
  { value: "all", label: "All types" },
  { value: "proximity", label: "Gender mixing" },
  { value: "uniform", label: "Uniform" },
] as const;

const PAGE_SIZE = 60;

function queryPath(status: StatusFilter, type: TypeFilter): string {
  const params = new URLSearchParams({ limit: String(PAGE_SIZE) });
  if (status !== "all") params.set("status", status);
  if (type !== "all") params.set("type", type);
  return `/api/v1/violations?${params}`;
}

export function ReviewQueue() {
  const [status, setStatus] = useState<StatusFilter>("pending");
  const [type, setType] = useState<TypeFilter>("all");
  const [openId, setOpenId] = useState<number | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const events = useApiQuery<Violation[]>(queryPath(status, type), { refreshMs: 10_000 });
  const list = events.data ?? [];
  const open = list.find((event) => event.id === openId) ?? null;

  const review = async (event: Violation, next: ViolationStatus, { undoable = true } = {}) => {
    setBusyId(event.id);
    try {
      const updated = await apiJson<Violation>(`/api/v1/violations/${event.id}/review?status=${next}`, {
        method: "POST",
      });
      events.mutate((current) =>
        current
          ?.map((item) => (item.id === updated.id ? updated : item))
          .filter((item) => status === "all" || item.status === status),
      );
      notifyEventsChanged();
      if (openId === event.id && status !== "all" && next !== status) setOpenId(null);
      const message =
        next === "confirmed" ? "Event confirmed" : next === "dismissed" ? "Event dismissed" : "Event reopened";
      toast.success(message, {
        description: `${EVENT_TYPE[event.type].label} · ${event.camera_id}`,
        action:
          undoable && next !== "pending"
            ? { label: "Undo", onClick: () => void review(updated, "pending", { undoable: false }) }
            : undefined,
      });
      if (!undoable) events.reload();
    } catch (error) {
      toast.error("Could not update the event", { description: errorMessage(error) });
    } finally {
      setBusyId(null);
    }
  };

  return (
    <>
      <PageHeader
        title="Review queue"
        description="Every detection is a flag for a person to check, never an automatic penalty. Confirm what the evidence shows, or dismiss it."
      />

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <Segmented label="Status" value={status} onChange={setStatus} options={STATUS_OPTIONS} />
        <Segmented label="Policy" value={type} onChange={setType} options={TYPE_OPTIONS} size="sm" />
      </div>

      {events.error && !events.data ? (
        <ErrorState message={events.error} onRetry={events.reload} />
      ) : events.loading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-80 rounded-xl" />
          ))}
        </div>
      ) : list.length === 0 ? (
        <EmptyState
          icon={<ShieldCheck />}
          title={status === "pending" ? "Nothing awaiting review" : "No events here"}
          description={
            status === "pending"
              ? "New detections appear here automatically as cameras report them."
              : "Try another status or policy filter."
          }
        />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
            {list.map((event) => (
              <EventCard
                key={event.id}
                event={event}
                busy={busyId === event.id}
                onOpen={() => setOpenId(event.id)}
                onReview={(next) => void review(event, next)}
              />
            ))}
          </div>
          {list.length === PAGE_SIZE && (
            <p className="mt-6 text-center text-xs text-muted-foreground">
              Showing the newest {PAGE_SIZE} events. Review these to see older ones.
            </p>
          )}
        </>
      )}

      <Dialog
        open={open !== null}
        onClose={() => setOpenId(null)}
        size="xl"
        title={open ? EVENT_TYPE[open.type].label : ""}
        description={open ? `${open.camera_id} · ${formatDateTime(open.timestamp)}` : undefined}
        footer={
          open && (
            <ReviewActions
              event={open}
              busy={busyId === open.id}
              onReview={(next) => void review(open, next)}
            />
          )
        }
      >
        {open && (
          <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_260px]">
            <EvidenceImage
              url={open.snapshot_url}
              alt={`Evidence for ${EVENT_TYPE[open.type].label.toLowerCase()} event ${open.id}`}
              className="aspect-video w-full rounded-lg object-contain"
            />
            <dl className="divide-y divide-border">
              <DetailRow label="Status">
                <Badge tone={EVENT_STATUS[open.status].tone}>{EVENT_STATUS[open.status].label}</Badge>
              </DetailRow>
              <DetailRow label="Confidence">{confidenceLabel(open.confidence_score)}</DetailRow>
              <DetailRow label="Camera">{open.camera_id}</DetailRow>
              <DetailRow label="Detected">{formatDateTime(open.timestamp)}</DetailRow>
              {open.reviewed_at && <DetailRow label="Reviewed">{formatDateTime(open.reviewed_at)}</DetailRow>}
              <div className="py-2 text-sm">
                <dt className="text-muted-foreground">Details</dt>
                <dd className="mt-1">{open.details ?? "No details recorded"}</dd>
              </div>
            </dl>
          </div>
        )}
      </Dialog>
    </>
  );
}

function ReviewActions({
  event,
  busy,
  onReview,
}: {
  event: Violation;
  busy: boolean;
  onReview: (next: ViolationStatus) => void;
}) {
  if (event.status !== "pending") {
    return (
      <Button variant="secondary" size="sm" onClick={() => onReview("pending")} loading={busy}>
        <RotateCcw />
        Reopen
      </Button>
    );
  }
  return (
    <>
      <Button variant="secondary" size="sm" onClick={() => onReview("dismissed")} disabled={busy}>
        <Ban />
        Dismiss
      </Button>
      <Button variant="primary" size="sm" onClick={() => onReview("confirmed")} loading={busy}>
        <Check />
        Confirm
      </Button>
    </>
  );
}

function EventCard({
  event,
  busy,
  onOpen,
  onReview,
}: {
  event: Violation;
  busy: boolean;
  onOpen: () => void;
  onReview: (next: ViolationStatus) => void;
}) {
  const type = EVENT_TYPE[event.type];
  const status = EVENT_STATUS[event.status];
  return (
    <Card className="group flex flex-col overflow-hidden transition-shadow hover:shadow-raised">
      <button
        type="button"
        onClick={onOpen}
        className="relative block aspect-[4/3] w-full overflow-hidden bg-surface-sunken"
        aria-label={`Open evidence for event ${event.id}`}
      >
        <EvidenceImage
          url={event.snapshot_url}
          alt=""
          className="size-full transition-transform duration-300 group-hover:scale-[1.02]"
        />
        <span className="absolute top-2.5 left-2.5">
          <Badge tone={type.tone} className="bg-surface/90 shadow-card backdrop-blur" dot>
            {type.label}
          </Badge>
        </span>
        <span className="absolute right-2.5 bottom-2.5 grid size-7 place-items-center rounded-md bg-black/55 text-white opacity-0 transition-opacity group-hover:opacity-100">
          <Maximize2 className="size-3.5" aria-hidden="true" />
        </span>
      </button>

      <div className="flex flex-1 flex-col gap-3 p-4">
        <p className="line-clamp-2 min-h-10 text-sm">{event.details ?? "No details recorded"}</p>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1.5">
            <Camera className="size-3.5" aria-hidden="true" />
            {event.camera_id}
          </span>
          <time dateTime={event.timestamp} title={formatDateTime(event.timestamp)} className="inline-flex items-center gap-1.5">
            <Clock className="size-3.5" aria-hidden="true" />
            {timeAgo(event.timestamp)}
          </time>
          <span className="inline-flex items-center gap-1.5" title="Detector confidence">
            <Gauge className="size-3.5" aria-hidden="true" />
            {confidenceLabel(event.confidence_score)}
          </span>
        </div>
      </div>

      <div className="flex items-center justify-between gap-2 border-t border-border px-4 py-3">
        {event.status === "pending" ? (
          <>
            <Button variant="ghost" size="sm" onClick={() => onReview("dismissed")} disabled={busy}>
              <Ban />
              Dismiss
            </Button>
            <Button variant="primary" size="sm" onClick={() => onReview("confirmed")} loading={busy}>
              <Check />
              Confirm
            </Button>
          </>
        ) : (
          <>
            <Badge tone={status.tone}>{status.label}</Badge>
            <Button variant="ghost" size="sm" onClick={() => onReview("pending")} loading={busy}>
              <RotateCcw />
              Reopen
            </Button>
          </>
        )}
      </div>
    </Card>
  );
}
