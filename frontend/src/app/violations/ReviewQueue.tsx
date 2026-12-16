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
import { type SegmentOption, Segmented } from "@/components/ui/segmented";
import { type MessageKeys, useI18n } from "@/i18n";
import { apiJson, errorMessage } from "@/lib/api";
import { notifyEventsChanged } from "@/lib/events";
import { describeEvent, personLabel } from "@/lib/event-text";
import { formatDateTime, timeAgo } from "@/lib/format";
import { EVENT_STATUS, EVENT_TYPE, confidenceLabel } from "@/lib/labels";
import type { Violation, ViolationStatus, ViolationType } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

type StatusFilter = ViolationStatus | "all";
type TypeFilter = ViolationType | "all";

const STATUS_OPTIONS: { value: StatusFilter; label: MessageKeys }[] = [
  { value: "pending", label: "labels.eventStatus.pending" },
  { value: "confirmed", label: "labels.eventStatus.confirmed" },
  { value: "dismissed", label: "labels.eventStatus.dismissed" },
  { value: "all", label: "common.state.all" },
];

const TYPE_OPTIONS: { value: TypeFilter; label: MessageKeys }[] = [
  { value: "all", label: "review.filters.allTypes" },
  { value: "proximity", label: "labels.eventType.proximity" },
  { value: "uniform", label: "labels.eventTypeShort.uniform" },
];

const TOAST: Record<ViolationStatus, MessageKeys> = {
  confirmed: "review.toast.confirmed",
  dismissed: "review.toast.dismissed",
  pending: "review.toast.reopened",
};

/** Keeps a Latin ID in its own direction inside plain text (toasts) in Urdu. */
const isolate = (text: string) => `\u2068${text}\u2069`;

const PAGE_SIZE = 60;

function queryPath(status: StatusFilter, type: TypeFilter): string {
  const params = new URLSearchParams({ limit: String(PAGE_SIZE) });
  if (status !== "all") params.set("status", status);
  if (type !== "all") params.set("type", type);
  return `/api/v1/violations?${params}`;
}

export function ReviewQueue() {
  const { t, rich } = useI18n();
  const [status, setStatus] = useState<StatusFilter>("pending");
  const [type, setType] = useState<TypeFilter>("all");
  const [openId, setOpenId] = useState<number | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const events = useApiQuery<Violation[]>(queryPath(status, type), { refreshMs: 10_000 });
  const list = events.data ?? [];
  const open = list.find((event) => event.id === openId) ?? null;
  const statusOptions: SegmentOption<StatusFilter>[] = STATUS_OPTIONS.map((o) => ({ value: o.value, label: t(o.label) }));
  const typeOptions: SegmentOption<TypeFilter>[] = TYPE_OPTIONS.map((o) => ({ value: o.value, label: t(o.label) }));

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
      toast.success(t(TOAST[next]), {
        description: t("review.toast.summary", {
          type: t(EVENT_TYPE[event.type].label),
          camera: isolate(event.camera_id),
        }),
        action:
          undoable && next !== "pending"
            ? { label: t("common.actions.undo"), onClick: () => void review(updated, "pending", { undoable: false }) }
            : undefined,
      });
      if (!undoable) events.reload();
    } catch (error) {
      toast.error(t("review.toast.failed"), { description: errorMessage(error) });
    } finally {
      setBusyId(null);
    }
  };

  return (
    <>
      <PageHeader
        title={t("review.header.title")}
        description={t("review.header.description")}
      />

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <Segmented label={t("review.filters.status")} value={status} onChange={setStatus} options={statusOptions} />
        <Segmented
          label={t("review.filters.policy")}
          value={type}
          onChange={setType}
          options={typeOptions}
          size="sm"
        />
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
          title={t(status === "pending" ? "review.empty.pendingTitle" : "review.empty.otherTitle")}
          description={t(status === "pending" ? "review.empty.pendingText" : "review.empty.otherText")}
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
              {t("review.showingNewest", { count: PAGE_SIZE })}
            </p>
          )}
        </>
      )}

      <Dialog
        open={open !== null}
        onClose={() => setOpenId(null)}
        size="xl"
        title={open ? t(EVENT_TYPE[open.type].label) : ""}
        description={
          open
            ? rich("review.detail.subtitle", {
                camera: <bdi>{open.camera_id}</bdi>,
                time: formatDateTime(open.timestamp),
              })
            : undefined
        }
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
            <div className="flex min-w-0 flex-col gap-4">
              <EvidenceImage
                url={open.snapshot_url}
                alt={t(`review.evidenceAlt.${open.type}`, { id: String(open.id) })}
                className="aspect-video w-full rounded-lg object-contain"
              />
              {open.facts && open.facts.people.length > 0 && (
                <section aria-labelledby="event-people">
                  <h3 id="event-people" className="mb-2 text-sm font-medium">
                    {t("review.detail.people")}
                  </h3>
                  <ul className="flex flex-wrap gap-3">
                    {open.facts.people.map((person) => {
                      const label = personLabel(person, t);
                      return (
                        <li key={`${person.role}-${person.track}`} className="flex w-32 flex-col gap-1.5">
                          <EvidenceImage
                            url={person.crop_url}
                            alt={t("review.event.cropAlt", { person: label })}
                            className="aspect-[3/4] w-full rounded-lg object-contain"
                          />
                          <span className="text-xs text-muted-foreground">{label}</span>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              )}
            </div>
            <dl className="divide-y divide-border">
              <DetailRow label={t("review.detail.status")}>
                <Badge tone={EVENT_STATUS[open.status].tone}>{t(EVENT_STATUS[open.status].label)}</Badge>
              </DetailRow>
              <DetailRow label={t("review.detail.confidence")}>{confidenceLabel(open.confidence_score)}</DetailRow>
              <DetailRow label={t("review.detail.camera")}>
                <bdi>{open.camera_id}</bdi>
              </DetailRow>
              <DetailRow label={t("review.detail.detected")}>{formatDateTime(open.timestamp)}</DetailRow>
              {open.reviewed_at && (
                <DetailRow label={t("review.detail.reviewed")}>{formatDateTime(open.reviewed_at)}</DetailRow>
              )}
              <div className="py-2 text-sm">
                <dt className="text-muted-foreground">{t("review.detail.details")}</dt>
                <dd className="mt-1">{describeEvent(open, t) ?? t("review.detail.noDetails")}</dd>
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
  const { t } = useI18n();
  if (event.status !== "pending") {
    return (
      <Button variant="secondary" size="sm" onClick={() => onReview("pending")} loading={busy}>
        <RotateCcw className="rtl:-scale-x-100" />
        {t("review.actions.reopen")}
      </Button>
    );
  }
  return (
    <>
      <Button variant="secondary" size="sm" onClick={() => onReview("dismissed")} disabled={busy}>
        <Ban />
        {t("review.actions.dismiss")}
      </Button>
      <Button variant="primary" size="sm" onClick={() => onReview("confirmed")} loading={busy}>
        <Check />
        {t("common.actions.confirm")}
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
  const { t } = useI18n();
  const type = EVENT_TYPE[event.type];
  const status = EVENT_STATUS[event.status];
  return (
    <Card className="group flex flex-col overflow-hidden transition-shadow hover:shadow-raised">
      <button
        type="button"
        onClick={onOpen}
        className="relative block aspect-[4/3] w-full overflow-hidden bg-surface-sunken"
        aria-label={t("review.card.openEvidence", { id: String(event.id) })}
      >
        <EvidenceImage
          url={event.snapshot_url}
          alt=""
          className="size-full transition-transform duration-300 group-hover:scale-[1.02]"
        />
        <span className="absolute start-2.5 top-2.5">
          <Badge tone={type.tone} className="bg-surface/90 shadow-card backdrop-blur" dot>
            {t(type.label)}
          </Badge>
        </span>
        <span className="absolute end-2.5 bottom-2.5 grid size-7 place-items-center rounded-md bg-black/55 text-white opacity-0 transition-opacity group-hover:opacity-100">
          <Maximize2 className="size-3.5" aria-hidden="true" />
        </span>
      </button>

      <div className="flex flex-1 flex-col gap-3 p-4">
        <p className="line-clamp-2 min-h-10 text-sm">{describeEvent(event, t) ?? t("review.detail.noDetails")}</p>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1.5">
            <Camera className="size-3.5" aria-hidden="true" />
            <bdi>{event.camera_id}</bdi>
          </span>
          <time dateTime={event.timestamp} title={formatDateTime(event.timestamp)} className="inline-flex items-center gap-1.5">
            <Clock className="size-3.5" aria-hidden="true" />
            {timeAgo(event.timestamp)}
          </time>
          <span className="inline-flex items-center gap-1.5" title={t("review.card.detectorConfidence")}>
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
              {t("review.actions.dismiss")}
            </Button>
            <Button variant="primary" size="sm" onClick={() => onReview("confirmed")} loading={busy}>
              <Check />
              {t("common.actions.confirm")}
            </Button>
          </>
        ) : (
          <>
            <Badge tone={status.tone}>{t(status.label)}</Badge>
            <Button variant="ghost" size="sm" onClick={() => onReview("pending")} loading={busy}>
              <RotateCcw className="rtl:-scale-x-100" />
              {t("review.actions.reopen")}
            </Button>
          </>
        )}
      </div>
    </Card>
  );
}
