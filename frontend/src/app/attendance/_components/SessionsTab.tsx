"use client";

import { ArrowLeft, CalendarDays, Check, CheckCheck, Lock, LockOpen, X } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Avatar, ProgressBar } from "@/components/ui/display";
import { Callout, EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Segmented } from "@/components/ui/segmented";
import { type MessageKeys, useI18n } from "@/i18n";
import { apiJson, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDay, formatNumber, shortTime } from "@/lib/format";
import type { AttendanceRecord, AttendanceStatus, ClassSession, Course } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

import { ATTENDANCE_API, COURSE_TYPE_LABEL, groupByWeek } from "./helpers";

type Filter = "all" | "pending" | "completed";

const NO_SESSIONS: ClassSession[] = [];

export function SessionsTab({ course, onAttendanceChanged }: { course: Course; onAttendanceChanged: () => void }) {
  const { t } = useI18n();
  const sessions = useApiQuery<ClassSession[]>(`${ATTENDANCE_API}/courses/${course.id}/sessions`);
  const [openId, setOpenId] = useState<number | null>(null);
  const [filter, setFilter] = useState<Filter>("all");

  const list = sessions.data ?? NO_SESSIONS;
  const completed = list.filter((s) => s.status === "completed").length;
  const weeks = useMemo(
    () =>
      groupByWeek(
        course,
        list.filter((s) => filter === "all" || s.status === filter),
      ),
    [course, list, filter],
  );
  const open = list.find((s) => s.id === openId);

  const setSessionStatus = (id: number, status: ClassSession["status"]) =>
    sessions.mutate((current) => current?.map((s) => (s.id === id ? { ...s, status } : s)));

  if (open) {
    return (
      <SessionRegister
        course={course}
        session={open}
        onBack={() => setOpenId(null)}
        onStatusChange={(status) => {
          setSessionStatus(open.id, status);
          onAttendanceChanged();
        }}
        onMarked={onAttendanceChanged}
      />
    );
  }

  return (
    <Card>
      <CardHeader
        title={t("attendance.sessions.title")}
        description={
          sessions.data
            ? t("attendance.sessions.progress", { done: completed, count: list.length })
            : t("attendance.sessions.descriptionLoading")
        }
        icon={<CalendarDays />}
        actions={
          <Segmented
            label={t("attendance.sessions.filterLabel")}
            size="sm"
            value={filter}
            onChange={setFilter}
            options={[
              { value: "all", label: t("common.state.all"), count: list.length },
              { value: "pending", label: t("attendance.sessions.toTake"), count: list.length - completed },
              { value: "completed", label: t("attendance.sessions.taken"), count: completed },
            ]}
          />
        }
      />
      {list.length > 0 && (
        <div className="px-5 pb-4">
          <ProgressBar value={(completed / list.length) * 100} barClassName="bg-success" />
        </div>
      )}
      <CardBody>
        {sessions.error && !sessions.data ? (
          <ErrorState message={sessions.error} onRetry={sessions.reload} />
        ) : sessions.loading ? (
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 6 }, (_, i) => (
              <Skeleton key={i} className="h-16" />
            ))}
          </div>
        ) : weeks.length === 0 ? (
          <EmptyState
            icon={<CalendarDays />}
            title={list.length === 0 ? t("attendance.sessions.emptyTitle") : t("attendance.sessions.noMatchTitle")}
            description={
              list.length === 0
                ? t("attendance.sessions.emptyDescription")
                : t("attendance.sessions.noMatchDescription")
            }
          />
        ) : (
          <div className="flex flex-col gap-6">
            {weeks.map(({ week, sessions: items }) => (
              <section key={week} aria-label={t("attendance.sessions.week", { week })}>
                <h3 className="mb-2 text-xs font-semibold tracking-[0.06em] text-muted-foreground uppercase">
                  {t("attendance.sessions.week", { week })}
                </h3>
                <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
                  {items.map((session) => (
                    <button
                      key={session.id}
                      type="button"
                      onClick={() => setOpenId(session.id)}
                      className="flex items-center gap-3 rounded-lg border border-border bg-surface px-3.5 py-3 text-start transition-[border-color,background-color] hover:border-primary/40 hover:bg-surface-muted/60"
                    >
                      <span
                        className={cn(
                          "grid size-9 shrink-0 place-items-center rounded-lg",
                          session.status === "completed" ? "bg-success/12 text-success" : "bg-surface-muted text-muted-foreground",
                        )}
                      >
                        {session.status === "completed" ? <Check className="size-4" /> : <CalendarDays className="size-4" />}
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-medium">{formatDay(session.date)}</p>
                        <p className="tabular text-xs text-muted-foreground">
                          <bdi>
                            {shortTime(session.start_time)}–{shortTime(session.end_time)}
                          </bdi>
                        </p>
                      </div>
                      <Badge tone={session.session_type === "lab" ? "info" : "primary"}>
                        {t(COURSE_TYPE_LABEL[session.session_type])}
                      </Badge>
                    </button>
                  ))}
                </div>
              </section>
            ))}
          </div>
        )}
      </CardBody>
    </Card>
  );
}

const MARKS: { status: AttendanceStatus; label: MessageKeys; icon: typeof Check; active: string }[] = [
  { status: "present", label: "attendance.register.present", icon: Check, active: "bg-success text-white ring-success" },
  { status: "absent", label: "attendance.register.absent", icon: X, active: "bg-danger text-white ring-danger" },
];

function SessionRegister({
  course,
  session,
  onBack,
  onStatusChange,
  onMarked,
}: {
  course: Course;
  session: ClassSession;
  onBack: () => void;
  onStatusChange: (status: ClassSession["status"]) => void;
  onMarked: () => void;
}) {
  const { t } = useI18n();
  const register = useApiQuery<AttendanceRecord[]>(`${ATTENDANCE_API}/sessions/${session.id}/attendance`);
  const [busy, setBusy] = useState<string | null>(null);
  const records = register.data ?? [];
  const locked = session.status === "completed";
  const counts = {
    present: records.filter((r) => r.status === "present").length,
    absent: records.filter((r) => r.status === "absent").length,
    unmarked: records.filter((r) => r.status === "unmarked").length,
  };

  const mark = async (records: AttendanceRecord[], status: AttendanceStatus) => {
    const results = await Promise.allSettled(
      records.map((record) =>
        apiJson(`${ATTENDANCE_API}/attendance/${record.id}?status=${status}`, { method: "PUT" }).then(() => record.id),
      ),
    );
    const done = new Set(results.flatMap((r) => (r.status === "fulfilled" ? [r.value] : [])));
    register.mutate((current) => current?.map((r) => (done.has(r.id) ? { ...r, status } : r)));
    const failed = results.find((r): r is PromiseRejectedResult => r.status === "rejected");
    if (failed) toast.error(t("attendance.register.someFailed"), { description: errorMessage(failed.reason) });
    if (done.size === 0) return;
    onMarked();
    // The server submits the register as soon as a mark leaves nobody unmarked.
    const stillUnmarked = (register.data ?? []).some((r) => r.status === "unmarked" && !done.has(r.id));
    if (!stillUnmarked && !locked) {
      onStatusChange("completed");
      toast.success(t("attendance.register.allMarked"));
    }
  };

  const markOne = async (record: AttendanceRecord, status: AttendanceStatus) => {
    if (locked || record.status === status) return;
    setBusy(`record-${record.id}`);
    await mark([record], status);
    setBusy(null);
  };

  const markAllPresent = async () => {
    setBusy("all");
    await mark(records.filter((r) => r.status === "unmarked"), "present");
    setBusy(null);
  };

  const setLocked = async (lock: boolean) => {
    setBusy("lock");
    try {
      await apiJson(`${ATTENDANCE_API}/sessions/${session.id}/status?status=${lock ? "completed" : "pending"}`, {
        method: "PUT",
      });
      onStatusChange(lock ? "completed" : "pending");
      toast.success(lock ? t("attendance.register.submittedToast") : t("attendance.register.unlockedToast"));
    } catch (error) {
      toast.error(t("attendance.register.updateFailed"), { description: errorMessage(error) });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-4">
      <div>
        <Button variant="ghost" size="sm" onClick={onBack} className="-ms-2">
          <ArrowLeft className="rtl:-scale-x-100" />
          {t("attendance.register.allSessions")}
        </Button>
      </div>

      <Card>
        <div className="flex flex-wrap items-start justify-between gap-4 p-5">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={session.session_type === "lab" ? "info" : "primary"}>
                {t(COURSE_TYPE_LABEL[session.session_type])}
              </Badge>
              <Badge tone={locked ? "success" : "warning"} dot>
                {locked ? t("attendance.register.submitted") : t("attendance.register.open")}
              </Badge>
            </div>
            <h2 className="mt-2 text-lg font-semibold tracking-tight">
              {formatDay(session.date, { weekday: "long", month: "long", day: "numeric", year: "numeric" })}
            </h2>
            <p className="tabular text-sm text-muted-foreground">
              <bdi>{course.course_code}</bdi> ·{" "}
              <bdi>
                {shortTime(session.start_time)}–{shortTime(session.end_time)}
              </bdi>
            </p>
          </div>
          <dl className="flex gap-2 text-center">
            {(
              [
                ["attendance.register.present", counts.present, "text-success"],
                ["attendance.register.absent", counts.absent, "text-danger"],
                ["attendance.register.unmarked", counts.unmarked, "text-muted-foreground"],
              ] as const
            ).map(([label, value, tone]) => (
              <div key={label} className="min-w-20 rounded-lg bg-surface-muted px-3 py-2">
                <dt className="text-[11px] text-muted-foreground">{t(label)}</dt>
                <dd className={cn("tabular text-lg font-semibold", tone)}>{formatNumber(value)}</dd>
              </div>
            ))}
          </dl>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-surface-muted/50 px-5 py-3">
          <p className="text-xs text-muted-foreground">
            {locked ? t("attendance.register.lockedHint") : t("attendance.register.openHint")}
          </p>
          <div className="flex gap-2">
            {!locked && counts.unmarked > 0 && (
              <Button variant="secondary" size="sm" onClick={() => void markAllPresent()} loading={busy === "all"} disabled={busy !== null}>
                <CheckCheck />
                {t("attendance.register.markRemaining")}
              </Button>
            )}
            {locked ? (
              <Button variant="secondary" size="sm" onClick={() => void setLocked(false)} loading={busy === "lock"}>
                <LockOpen />
                {t("attendance.register.unlock")}
              </Button>
            ) : (
              <Button size="sm" onClick={() => void setLocked(true)} loading={busy === "lock"} disabled={busy !== null || records.length === 0}>
                <Lock />
                {t("attendance.register.submit")}
              </Button>
            )}
          </div>
        </div>
      </Card>

      <Card>
        <CardBody className="px-2 py-2">
          {register.error && !register.data ? (
            <ErrorState message={register.error} onRetry={register.reload} className="m-3" />
          ) : register.loading ? (
            <div className="space-y-2 p-3">
              {Array.from({ length: 5 }, (_, i) => (
                <Skeleton key={i} className="h-12" />
              ))}
            </div>
          ) : records.length === 0 ? (
            <Callout tone="warning" className="m-3" title={t("attendance.register.emptyTitle")}>
              {t("attendance.register.emptyBody")}
            </Callout>
          ) : (
            <ul className="divide-y divide-border">
              {records.map((record) => (
                <li key={record.id} className="flex flex-wrap items-center gap-3 px-3 py-2.5">
                  <Avatar name={record.student.name} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{record.student.name}</p>
                    <p className="truncate font-mono text-xs text-muted-foreground">
                      <bdi>{record.student.student_roll_no ?? "—"}</bdi>
                    </p>
                  </div>
                  <div className="flex gap-1.5" role="group" aria-label={t("attendance.register.attendanceFor", { name: record.student.name })}>
                    {MARKS.map(({ status, label, icon: Icon, active }) => {
                      const selected = record.status === status;
                      return (
                        <button
                          key={status}
                          type="button"
                          aria-pressed={selected}
                          disabled={locked || busy !== null}
                          onClick={() => void markOne(record, status)}
                          className={cn(
                            "inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-[13px] font-medium ring-1 transition-colors disabled:cursor-not-allowed",
                            selected
                              ? active
                              : "bg-surface text-muted-foreground ring-border hover:text-foreground enabled:hover:bg-surface-muted",
                            locked && !selected && "opacity-40",
                          )}
                        >
                          <Icon className="size-3.5" aria-hidden="true" />
                          {t(label)}
                        </button>
                      );
                    })}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
