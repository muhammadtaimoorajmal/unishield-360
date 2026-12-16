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

import { CourseSummaryName } from "@/components/academics/CourseSummaryName";
import { useCurrentUser } from "@/components/auth/AuthProvider";
import { EvidenceImage } from "@/components/events/EvidenceImage";
import { Badge } from "@/components/ui/badge";
import { ButtonLink } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { PageHeader, ProgressBar, ProgressRing, StatCard } from "@/components/ui/display";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { type MessageKeys, intlLocale, useI18n } from "@/i18n";
import { isAdmin, isMonitoring, isStaff, roleLabel } from "@/lib/access";
import type { CurrentUser } from "@/lib/api";
import { describeEvent } from "@/lib/event-text";
import { onEventsChanged } from "@/lib/events";
import { firstName, formatNumber, formatPercent, greetingKey, startOfTodayIso, timeAgo } from "@/lib/format";
import { EVENT_STATUS, EVENT_TYPE, eligibilityStyle, instructorLabel } from "@/lib/labels";
import type {
  ComponentHealth,
  Course,
  CourseType,
  Readiness,
  StudentSummary,
  Violation,
  ViolationSummary,
} from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

export function Dashboard() {
  const user = useCurrentUser();
  const { t, locale } = useI18n();
  // Fixed once per visit, so the greeting does not change while the page is open.
  const [now] = useState(() => new Date());
  const date = now.toLocaleDateString(intlLocale(locale), {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  });

  return (
    <>
      <PageHeader
        eyebrow={date}
        title={t("dashboard.title", { greeting: t(greetingKey(now)), name: firstName(user.name) })}
        description={t(DESCRIPTIONS[user.role])}
      />
      <div className="flex flex-col gap-8">
        {isMonitoring(user.role) && <MonitoringOverview />}
        {isStaff(user.role) && <AcademicOverview user={user} />}
        {user.role === "student" && <StudentOverview user={user} />}
      </div>
    </>
  );
}

const DESCRIPTIONS: Record<CurrentUser["role"], MessageKeys> = {
  owner: "dashboard.description.owner",
  admin: "dashboard.description.admin",
  security: "dashboard.description.security",
  faculty: "dashboard.description.faculty",
  student: "dashboard.description.student",
};

/* ------------------------------------------------------------------ monitoring */

function MonitoringOverview() {
  const { t } = useI18n();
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
        {t("dashboard.monitoring.heading")}
      </h2>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label={t("dashboard.monitoring.awaitingReview")}
          value={formatNumber(data?.pending ?? 0)}
          icon={<ShieldExclamationPoint />}
          tone={data && data.pending > 0 ? "warning" : "success"}
          hint={t(data && data.pending > 0 ? "dashboard.monitoring.openQueue" : "dashboard.monitoring.queueClear")}
          href="/violations"
          loading={summary.loading}
        />
        <StatCard
          label={t("dashboard.monitoring.mixingToday")}
          value={formatNumber(data?.by_type.proximity ?? 0)}
          icon={<UsersRound />}
          tone="mixing"
          loading={summary.loading}
        />
        <StatCard
          label={t("dashboard.monitoring.uniformToday")}
          value={formatNumber(data?.by_type.uniform ?? 0)}
          icon={<Shirt />}
          tone="uniform"
          loading={summary.loading}
        />
        <StatCard
          label={t("dashboard.monitoring.confirmedToday")}
          value={formatNumber(data?.by_status.confirmed ?? 0)}
          icon={<CircleCheck />}
          tone="primary"
          hint={data ? t("dashboard.monitoring.dismissedCount", { count: data.by_status.dismissed }) : undefined}
          loading={summary.loading}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader
            title={t("dashboard.monitoring.latestTitle")}
            description={t("dashboard.monitoring.latestDescription")}
            actions={
              <ButtonLink href="/violations" variant="ghost" size="sm">
                {t("dashboard.monitoring.reviewQueue")}
                <ArrowRight className="rtl:-scale-x-100" />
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
                title={t("dashboard.monitoring.emptyTitle")}
                description={t("dashboard.monitoring.emptyDescription")}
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
  const { t } = useI18n();
  const type = EVENT_TYPE[event.type];
  const status = EVENT_STATUS[event.status];
  return (
    <li>
      <Link
        href="/violations"
        className="flex items-center gap-4 rounded-lg px-3 py-3 transition-colors hover:bg-surface-muted"
      >
        <EvidenceImage
          url={event.snapshot_url}
          alt=""
          deleted={event.evidence_deleted_at !== null}
          className="h-12 w-16 shrink-0 rounded-md text-[10px]"
        />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={type.tone} dot>
              {t(type.label)}
            </Badge>
            <bdi className="text-xs text-muted-foreground">{event.camera_id}</bdi>
          </div>
          <p className="mt-1 truncate text-sm text-muted-foreground">
            {describeEvent(event, t) ?? t("dashboard.monitoring.noDetails")}
          </p>
        </div>
        <div className="hidden shrink-0 flex-col items-end gap-1 sm:flex">
          <Badge tone={status.tone}>{t(status.label)}</Badge>
          <time dateTime={event.timestamp} className="text-xs text-muted-foreground">
            {timeAgo(event.timestamp)}
          </time>
        </div>
      </Link>
    </li>
  );
}

const HEALTH_ROWS = [
  { key: "camera", label: "dashboard.health.camera", icon: Camera },
  { key: "model", label: "dashboard.health.model", icon: Cpu },
  { key: "database", label: "dashboard.health.database", icon: Database },
] as const satisfies readonly { key: string; label: MessageKeys; icon: unknown }[];

const HEALTH_TONE: Record<
  ComponentHealth["status"],
  { badge: "success" | "warning" | "danger" | "neutral"; text: MessageKeys }
> = {
  ok: { badge: "success", text: "dashboard.health.ok" },
  degraded: { badge: "warning", text: "dashboard.health.degraded" },
  down: { badge: "danger", text: "dashboard.health.down" },
  disabled: { badge: "neutral", text: "dashboard.health.disabled" },
};

function HealthCard({ health, error }: { health: Readiness | undefined; error: string | null }) {
  const { t } = useI18n();
  return (
    <Card>
      <CardHeader
        title={t("dashboard.health.title")}
        description={
          health ? t("dashboard.health.version", { version: health.version }) : t("dashboard.health.liveStatus")
        }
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
                  <p className="text-sm font-medium">{t(label)}</p>
                  <p className="truncate text-xs text-muted-foreground">
                    {error && !component
                      ? t("dashboard.health.unavailable")
                      : tone
                        ? t(tone.text)
                        : t("dashboard.health.checking")}
                    {/* Technical detail from the server (schema, fps, errors) is not translated. */}
                    {component?.detail && (
                      <>
                        {" · "}
                        <bdi dir="ltr">{component.detail}</bdi>
                      </>
                    )}
                  </p>
                </div>
                {tone ? (
                  <Badge tone={tone.badge} dot>
                    {t(tone.text)}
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

const COURSE_TYPE: Record<CourseType, MessageKeys> = {
  theory: "dashboard.academics.courseType.theory",
  lab: "dashboard.academics.courseType.lab",
  combined: "dashboard.academics.courseType.combined",
};

function AcademicOverview({ user }: { user: CurrentUser }) {
  const { t, locale } = useI18n();
  const courses = useApiQuery<Course[]>("/api/v1/attendance_module/courses");
  const list = courses.data ?? [];
  const weeklyHours = list.reduce((sum, c) => sum + c.theory_weekly_hours + c.lab_weekly_hours, 0);
  const semesters = new Set(list.map((c) => c.semester_name).filter(Boolean));
  const separator = locale === "ur" ? "، " : ", ";

  return (
    <section aria-labelledby="academic-title" className="flex flex-col gap-4">
      <div className="flex items-end justify-between gap-4">
        <h2 id="academic-title" className="text-base font-semibold tracking-tight">
          {t("dashboard.academics.heading")}
        </h2>
        <ButtonLink href="/attendance" variant="ghost" size="sm">
          {t("dashboard.academics.openAttendance")}
          <ArrowRight className="rtl:-scale-x-100" />
        </ButtonLink>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard
          label={t("dashboard.academics.courses")}
          value={formatNumber(list.length)}
          icon={<BookOpen />}
          loading={courses.loading}
        />
        <StatCard
          label={t("dashboard.academics.contactHours")}
          value={formatNumber(weeklyHours)}
          icon={<CalendarCheck2 />}
          tone="info"
          loading={courses.loading}
        />
        <StatCard
          label={t("dashboard.academics.semesters")}
          value={formatNumber(semesters.size)}
          icon={<CalendarCheck2 />}
          tone="success"
          hint={[...semesters].slice(0, 2).join(separator) || undefined}
          loading={courses.loading}
        />
      </div>
      <Card>
        <CardHeader
          title={t("dashboard.academics.courses")}
          description={t(isAdmin(user.role) ? "dashboard.academics.allCourses" : "dashboard.academics.yourCourses")}
        />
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
              title={t("dashboard.academics.emptyTitle")}
              description={t("dashboard.academics.emptyDescription")}
              action={
                <ButtonLink href="/attendance" size="sm">
                  {t("dashboard.academics.createCourse")}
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
                    <span
                      dir="ltr"
                      className="grid size-9 shrink-0 place-items-center rounded-lg bg-primary/10 font-mono text-[11px] font-semibold text-primary"
                    >
                      {course.course_code.split("-")[0].slice(0, 4)}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">{course.name}</p>
                      <p className="truncate text-xs text-muted-foreground">
                        <bdi>{course.course_code}</bdi> · <bdi>{course.instructor ?? t("dashboard.academics.noInstructor")}</bdi>{" "}
                        · {t("dashboard.academics.weeks", { count: course.semester_weeks })}
                      </p>
                    </div>
                    <Badge>{COURSE_TYPE[course.type] ? t(COURSE_TYPE[course.type]) : course.type}</Badge>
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

const ELIGIBLE_FROM = 75;
const AT_RISK_FROM = 65;

function StudentOverview({ user }: { user: CurrentUser }) {
  const { t, rich } = useI18n();
  const summary = useApiQuery<StudentSummary>(`/api/v1/attendance_module/students/${user.id}/summary`);
  const courses = summary.data?.courses ?? [];
  const atRisk = courses.filter((c) => c.eligibility !== "Eligible").length;

  return (
    <section aria-labelledby="student-title" className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <h2 id="student-title" className="text-base font-semibold tracking-tight">
          {t("dashboard.student.heading")}
        </h2>
        {user.student_roll_no && (
          <span className="text-sm text-muted-foreground">
            {t(roleLabel(user.role))} · <bdi className="font-mono">{user.student_roll_no}</bdi>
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
          title={t("dashboard.student.emptyTitle")}
          description={t("dashboard.student.emptyDescription")}
        />
      ) : (
        <>
          {atRisk > 0 && (
            <div className="rounded-xl border border-warning/35 bg-warning/8 px-4 py-3 text-sm">
              <span className="font-medium">{t("dashboard.student.atRisk", { count: atRisk })}</span>{" "}
              <span className="text-muted-foreground">{t("dashboard.student.atRiskAdvice")}</span>
            </div>
          )}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {courses.map((course) => {
              const style = eligibilityStyle(course.eligibility);
              const stats: [MessageKeys, number][] = [
                ["dashboard.student.attended", course.attended],
                ["dashboard.student.absent", course.absent],
                ["dashboard.student.upcoming", course.pending_sessions],
              ];
              return (
                <Card key={course.course_code} className="p-5">
                  <div className="flex items-start gap-4">
                    <ProgressRing value={course.percentage} size={64} className={style.text}>
                      <span className="tabular text-sm font-semibold text-foreground">
                        {formatPercent(course.percentage, 0)}
                      </span>
                    </ProgressRing>
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-medium">
                        <CourseSummaryName summary={course} />
                      </p>
                      <p className="truncate text-xs text-muted-foreground">
                        <bdi>{course.course_code}</bdi> · <bdi>{instructorLabel(t, course.instructor)}</bdi>
                      </p>
                      <Badge tone={style.tone} className="mt-2" dot>
                        {style.label ? t(style.label) : course.eligibility}
                      </Badge>
                    </div>
                  </div>
                  <dl className="mt-5 grid grid-cols-3 gap-2 text-center">
                    {stats.map(([label, value]) => (
                      <div key={label} className="rounded-lg bg-surface-muted px-2 py-2">
                        <dt className="text-[11px] text-muted-foreground">{t(label)}</dt>
                        <dd className="tabular text-sm font-semibold">{formatNumber(value)}</dd>
                      </div>
                    ))}
                  </dl>
                  <div className="mt-4">
                    <div className="mb-1.5 flex justify-between text-xs text-muted-foreground">
                      <span>{t("dashboard.student.classesHeld", { count: course.total_conducted })}</span>
                      <span>{t("dashboard.student.required", { percent: formatPercent(ELIGIBLE_FROM, 0) })}</span>
                    </div>
                    <div className="relative">
                      <ProgressBar value={course.percentage} barClassName={style.bar} />
                      <span className="absolute -top-[3px] start-3/4 h-3 w-px bg-foreground/40" aria-hidden="true" />
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>
          <p className="text-xs text-muted-foreground">
            {rich("dashboard.student.note", {
              threshold: <bdi>{formatPercent(ELIGIBLE_FROM, 0)}</bdi>,
              low: <bdi>{formatPercent(AT_RISK_FROM, 0)}</bdi>,
            })}
          </p>
        </>
      )}
    </section>
  );
}
