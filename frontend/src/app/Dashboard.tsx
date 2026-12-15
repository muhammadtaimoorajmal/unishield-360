"use client";

import {
  ArrowRight,
  BookOpen,
  CalendarCheck2,
  Camera,
  CircleCheck,
  Cpu,
  Database,
  Shirt,
  ShieldCheck,
  ShieldExclamationPoint,
  UsersRound,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useCurrentUser } from "@/components/auth/AuthProvider";
import { EvidenceImage } from "@/components/events/EvidenceImage";
import { Badge } from "@/components/ui/badge";
import { ButtonLink } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { PageHeader, ProgressBar, ProgressRing, StatCard } from "@/components/ui/display";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { ROLE_LABELS, isAdmin, isMonitoring, isStaff } from "@/lib/access";
import type { CurrentUser } from "@/lib/api";
import { cn } from "@/lib/cn";
import { onEventsChanged } from "@/lib/events";
import { firstName, formatPercent, greeting, startOfTodayIso, timeAgo } from "@/lib/format";
import { EVENT_STATUS, EVENT_TYPE, eligibilityStyle } from "@/lib/labels";
import type { ComponentHealth, Course, Readiness, StudentSummary, Violation, ViolationSummary } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

export function Dashboard() {
  const user = useCurrentUser();
  // Computed once per visit: today's date and greeting in the user's time zone.
  const [today] = useState(() => {
    const now = new Date();
    return {
      greeting: greeting(now),
      date: now.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric", year: "numeric" }),
    };
  });

  return (
    <>
      <PageHeader
        eyebrow={today.date}
        title={`${today.greeting}, ${firstName(user.name)}`}
        description={DESCRIPTIONS[user.role]}
      />
      <div className="flex flex-col gap-8">
        {isMonitoring(user.role) && <MonitoringOverview />}
        {isStaff(user.role) && <AcademicOverview user={user} />}
        {user.role === "student" && <StudentOverview user={user} />}
      </div>
    </>
  );
}

const DESCRIPTIONS: Record<CurrentUser["role"], string> = {
  owner: "Everything across the platform: policy events, system health, accounts and the academic calendar.",
  admin: "Policy events, system health and the academic calendar at a glance.",
  security: "Policy events from the campus cameras and what still needs your review.",
  faculty: "Your courses and how your students stand against the attendance requirement.",
  student: "Your attendance in each course and where you stand for the final exams.",
};

/* ------------------------------------------------------------------ monitoring */

function MonitoringOverview() {
  const [since] = useState(startOfTodayIso);
  const summary = useApiQuery<ViolationSummary>(`/api/v1/violations/summary?since=${encodeURIComponent(since)}`, {
    refreshMs: 15_000,
  });
  const recent = useApiQuery<Violation[]>("/api/v1/violations?limit=6", { refreshMs: 15_000 });
  const health = useApiQuery<Readiness>("/health/ready", { refreshMs: 30_000 });

  const reloadSummary = summary.reload;
  const reloadRecent = recent.reload;
  useEffect(
    () =>
      onEventsChanged(() => {
        reloadSummary();
        reloadRecent();
      }),
    [reloadSummary, reloadRecent],
  );

  const data = summary.data;
  return (
    <section aria-labelledby="monitoring-title" className="flex flex-col gap-4">
      <h2 id="monitoring-title" className="sr-only">
        Policy monitoring
      </h2>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Awaiting review"
          value={data?.pending ?? 0}
          icon={<ShieldExclamationPoint />}
          tone={data && data.pending > 0 ? "warning" : "success"}
          hint={data && data.pending > 0 ? "Open the review queue" : "Queue is clear"}
          href="/violations"
          loading={summary.loading}
        />
        <StatCard
          label="Gender-mixing alerts today"
          value={data?.by_type.proximity ?? 0}
          icon={<UsersRound />}
          tone="mixing"
          loading={summary.loading}
        />
        <StatCard
          label="Uniform alerts today"
          value={data?.by_type.uniform ?? 0}
          icon={<Shirt />}
          tone="uniform"
          loading={summary.loading}
        />
        <StatCard
          label="Confirmed today"
          value={data?.by_status.confirmed ?? 0}
          icon={<CircleCheck />}
          tone="primary"
          hint={data ? `${data.by_status.dismissed} dismissed` : undefined}
          loading={summary.loading}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader
            title="Latest events"
            description="Newest detections from every camera"
            actions={
              <ButtonLink href="/violations" variant="ghost" size="sm">
                Review queue
                <ArrowRight />
              </ButtonLink>
            }
          />
          <CardBody className="px-2 pb-2">
            {recent.error && !recent.data ? (
              <ErrorState message={recent.error} onRetry={recent.reload} className="mx-3 mb-3" />
            ) : recent.loading ? (
              <div className="space-y-2 px-3 pb-3">
                {Array.from({ length: 4 }, (_, i) => (
                  <Skeleton key={i} className="h-16" />
                ))}
              </div>
            ) : recent.data && recent.data.length > 0 ? (
              <ul className="divide-y divide-border">
                {recent.data.map((event) => (
                  <RecentEvent key={event.id} event={event} />
                ))}
              </ul>
            ) : (
              <EmptyState
                className="mx-3 mb-3"
                icon={<ShieldCheck />}
                title="No events yet"
                description="Detections from the cameras will appear here as they happen."
              />
            )}
          </CardBody>
        </Card>

        <HealthCard health={health.data} error={health.error} />
      </div>
    </section>
  );
}

function RecentEvent({ event }: { event: Violation }) {
  const type = EVENT_TYPE[event.type];
  const status = EVENT_STATUS[event.status];
  return (
    <li>
      <Link
        href="/violations"
        className="flex items-center gap-4 rounded-lg px-3 py-3 transition-colors hover:bg-surface-muted"
      >
        <EvidenceImage url={event.snapshot_url} alt="" className="h-12 w-16 shrink-0 rounded-md text-[10px]" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={type.tone} dot>
              {type.label}
            </Badge>
            <span className="text-xs text-muted-foreground">{event.camera_id}</span>
          </div>
          <p className="mt-1 truncate text-sm text-muted-foreground">{event.details ?? "No details recorded"}</p>
        </div>
        <div className="hidden shrink-0 flex-col items-end gap-1 sm:flex">
          <Badge tone={status.tone}>{status.label}</Badge>
          <time dateTime={event.timestamp} className="text-xs text-muted-foreground">
            {timeAgo(event.timestamp)}
          </time>
        </div>
      </Link>
    </li>
  );
}

const HEALTH_ROWS = [
  { key: "camera", label: "Camera pipeline", icon: Camera },
  { key: "model", label: "Detection model", icon: Cpu },
  { key: "database", label: "Database", icon: Database },
] as const;

const HEALTH_TONE: Record<ComponentHealth["status"], { badge: "success" | "warning" | "danger" | "neutral"; text: string }> = {
  ok: { badge: "success", text: "Operational" },
  degraded: { badge: "warning", text: "Degraded" },
  down: { badge: "danger", text: "Down" },
  disabled: { badge: "neutral", text: "Disabled" },
};

function HealthCard({ health, error }: { health: Readiness | undefined; error: string | null }) {
  return (
    <Card>
      <CardHeader
        title="System health"
        description={health ? `UniShield 360 v${health.version}` : "Live status of the platform"}
      />
      <CardBody>
        <ul className="flex flex-col gap-2">
          {HEALTH_ROWS.map(({ key, label, icon: Icon }) => {
            const component = health?.components[key];
            const tone = component ? HEALTH_TONE[component.status] : null;
            return (
              <li key={key} className="flex items-center gap-3 rounded-lg border border-border px-3 py-2.5">
                <span className="grid size-8 place-items-center rounded-lg bg-surface-muted text-muted-foreground">
                  <Icon className="size-4" aria-hidden="true" />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium">{label}</p>
                  <p className="truncate text-xs text-muted-foreground">
                    {component?.detail ?? (error ? "Status unavailable" : tone?.text ?? "Checking…")}
                  </p>
                </div>
                {tone ? (
                  <Badge tone={tone.badge} dot>
                    {tone.text}
                  </Badge>
                ) : (
                  <Skeleton className="h-5 w-16" />
                )}
              </li>
            );
          })}
        </ul>
        {error && <p className="mt-3 text-xs text-danger">{error}</p>}
      </CardBody>
    </Card>
  );
}

/* ------------------------------------------------------------------ academics */

function AcademicOverview({ user }: { user: CurrentUser }) {
  const courses = useApiQuery<Course[]>("/api/v1/attendance_module/courses");
  const list = courses.data ?? [];
  const weeklyHours = list.reduce((sum, c) => sum + c.theory_weekly_hours + c.lab_weekly_hours, 0);
  const semesters = new Set(list.map((c) => c.semester_name).filter(Boolean));

  return (
    <section aria-labelledby="academic-title" className="flex flex-col gap-4">
      <div className="flex items-end justify-between gap-4">
        <h2 id="academic-title" className="text-base font-semibold tracking-tight">
          Academics
        </h2>
        <ButtonLink href="/attendance" variant="ghost" size="sm">
          Open attendance
          <ArrowRight />
        </ButtonLink>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard label="Courses" value={list.length} icon={<BookOpen />} loading={courses.loading} />
        <StatCard label="Contact hours / week" value={weeklyHours} icon={<CalendarCheck2 />} tone="info" loading={courses.loading} />
        <StatCard
          label="Semesters"
          value={semesters.size}
          icon={<CalendarCheck2 />}
          tone="success"
          hint={[...semesters].slice(0, 2).join(", ") || undefined}
          loading={courses.loading}
        />
      </div>
      <Card>
        <CardHeader title="Courses" description={isAdmin(user.role) ? "Every course in the system" : "Courses you can manage"} />
        <CardBody className="px-2 pb-2">
          {courses.error && !courses.data ? (
            <ErrorState message={courses.error} onRetry={courses.reload} className="mx-3 mb-3" />
          ) : courses.loading ? (
            <div className="space-y-2 px-3 pb-3">
              <Skeleton className="h-12" />
              <Skeleton className="h-12" />
            </div>
          ) : list.length === 0 ? (
            <EmptyState
              className="mx-3 mb-3"
              icon={<BookOpen />}
              title="No courses yet"
              description="Create a course to generate its semester timetable and attendance registers."
              action={
                <ButtonLink href="/attendance" size="sm">
                  Create a course
                </ButtonLink>
              }
            />
          ) : (
            <ul className="divide-y divide-border">
              {list.slice(0, 6).map((course) => (
                <li key={course.id}>
                  <Link
                    href={`/attendance?course=${course.id}`}
                    className="flex items-center gap-4 rounded-lg px-3 py-3 transition-colors hover:bg-surface-muted"
                  >
                    <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-primary/10 font-mono text-[11px] font-semibold text-primary">
                      {course.course_code.split("-")[0].slice(0, 4)}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">{course.name}</p>
                      <p className="truncate text-xs text-muted-foreground">
                        {course.course_code} · {course.instructor ?? "No instructor"} · {course.semester_weeks} weeks
                      </p>
                    </div>
                    <Badge className="capitalize">{course.type}</Badge>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </CardBody>
      </Card>
    </section>
  );
}

/* ------------------------------------------------------------------ student */

function StudentOverview({ user }: { user: CurrentUser }) {
  const summary = useApiQuery<StudentSummary>(`/api/v1/attendance_module/students/${user.id}/summary`);
  const courses = summary.data?.courses ?? [];
  const atRisk = courses.filter((c) => c.eligibility !== "Eligible").length;

  return (
    <section aria-labelledby="student-title" className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <h2 id="student-title" className="text-base font-semibold tracking-tight">
          My attendance
        </h2>
        {user.student_roll_no && (
          <span className="text-sm text-muted-foreground">
            {ROLE_LABELS[user.role]} · <span className="font-mono">{user.student_roll_no}</span>
          </span>
        )}
      </div>

      {summary.error && !summary.data ? (
        <ErrorState message={summary.error} onRetry={summary.reload} />
      ) : summary.loading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 3 }, (_, i) => (
            <Skeleton key={i} className="h-44 rounded-xl" />
          ))}
        </div>
      ) : courses.length === 0 ? (
        <EmptyState
          icon={<BookOpen />}
          title="You are not enrolled in any course yet"
          description="Your courses appear here once your department enrolls you."
        />
      ) : (
        <>
          {atRisk > 0 && (
            <div className="rounded-xl border border-warning/35 bg-warning/8 px-4 py-3 text-sm">
              <span className="font-medium">
                {atRisk} {atRisk === 1 ? "course is" : "courses are"} below the attendance requirement.
              </span>{" "}
              <span className="text-muted-foreground">Attend the remaining classes to stay eligible for the final exam.</span>
            </div>
          )}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {courses.map((course) => {
              const style = eligibilityStyle(course.eligibility);
              return (
                <Card key={course.course_code} className="p-5">
                  <div className="flex items-start gap-4">
                    <ProgressRing value={course.percentage} size={64} className={style.text}>
                      <span className="tabular text-sm font-semibold text-foreground">
                        {Math.round(course.percentage)}%
                      </span>
                    </ProgressRing>
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-medium">{course.course}</p>
                      <p className="truncate text-xs text-muted-foreground">
                        {course.course_code} · {course.instructor}
                      </p>
                      <Badge tone={style.tone} className="mt-2" dot>
                        {course.eligibility}
                      </Badge>
                    </div>
                  </div>
                  <dl className="mt-5 grid grid-cols-3 gap-2 text-center">
                    {[
                      ["Attended", course.attended],
                      ["Absent", course.absent],
                      ["Upcoming", course.pending_sessions],
                    ].map(([label, value]) => (
                      <div key={label} className="rounded-lg bg-surface-muted px-2 py-2">
                        <dt className="text-[11px] text-muted-foreground">{label}</dt>
                        <dd className="tabular text-sm font-semibold">{value}</dd>
                      </div>
                    ))}
                  </dl>
                  <div className="mt-4">
                    <div className="mb-1.5 flex justify-between text-xs text-muted-foreground">
                      <span>{course.total_conducted} classes held</span>
                      <span>Required: 75%</span>
                    </div>
                    <div className="relative">
                      <ProgressBar value={course.percentage} barClassName={style.bar} />
                      <span className="absolute top-[-3px] left-3/4 h-3 w-px bg-foreground/40" aria-hidden="true" />
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>
          <p className={cn("text-xs text-muted-foreground")}>
            Percentages count completed classes only. Eligibility bands: 75% or more is eligible; {formatPercent(65, 0)}–75% is
            at risk.
          </p>
        </>
      )}
    </section>
  );
}
