"use client";

import { BookOpen, CalendarDays, Clock, Plus, Search, UserRound } from "lucide-react";
import { useMemo, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/display";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Input } from "@/components/ui/form";
import { useI18n } from "@/i18n";
import type { Course } from "@/lib/types";
import type { ApiQuery } from "@/lib/use-api";

import { COURSE_TYPE_LABEL, GENDER_ALLOCATION_LABEL, formatLongDay, parseDay } from "./helpers";

type Props = {
  courses: ApiQuery<Course[]>;
  canManage: boolean;
  onOpen: (course: Course) => void;
  onCreate: () => void;
};

export function CourseDirectory({ courses, canManage, onOpen, onCreate }: Props) {
  const { t } = useI18n();
  const [search, setSearch] = useState("");
  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    const list = courses.data ?? [];
    if (!term) return list;
    return list.filter((course) =>
      [course.course_code, course.name, course.instructor ?? "", course.semester_name ?? ""].some((value) =>
        value.toLowerCase().includes(term),
      ),
    );
  }, [courses.data, search]);

  return (
    <>
      <PageHeader
        title={t("attendance.title")}
        description={t("attendance.directory.description")}
        actions={
          canManage && (
            <Button onClick={onCreate}>
              <Plus />
              {t("attendance.directory.newCourse")}
            </Button>
          )
        }
      />

      {(courses.data?.length ?? 0) > 0 && (
        <div className="relative mb-5 max-w-sm">
          <Search className="pointer-events-none absolute top-1/2 start-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
          <Input
            type="search"
            placeholder={t("attendance.directory.searchPlaceholder")}
            aria-label={t("attendance.directory.searchLabel")}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            className="ps-9"
          />
        </div>
      )}

      {courses.error && !courses.data ? (
        <ErrorState message={courses.error} onRetry={courses.reload} />
      ) : courses.loading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-48 rounded-xl" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<BookOpen />}
          title={search ? t("attendance.directory.noMatchTitle") : t("attendance.directory.emptyTitle")}
          description={
            search ? t("attendance.directory.noMatchDescription") : t("attendance.directory.emptyDescription")
          }
          action={
            !search &&
            canManage && (
              <Button onClick={onCreate}>
                <Plus />
                {t("attendance.directory.newCourse")}
              </Button>
            )
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {filtered.map((course) => (
            <button
              key={course.id}
              type="button"
              onClick={() => onOpen(course)}
              className="group flex flex-col rounded-xl border border-border bg-surface p-5 text-start shadow-card transition-[border-color,box-shadow] hover:border-primary/40 hover:shadow-raised"
            >
              <div className="flex items-start justify-between gap-3">
                <span className="grid h-10 min-w-10 place-items-center rounded-lg bg-primary/10 px-2 font-mono text-xs font-semibold text-primary">
                  {course.course_code.split("-")[0].slice(0, 5)}
                </span>
                <div className="flex flex-wrap justify-end gap-1.5">
                  <Badge tone="primary">{t(COURSE_TYPE_LABEL[course.type])}</Badge>
                  {course.gender_allocation !== "mixed" && (
                    <Badge>{t(GENDER_ALLOCATION_LABEL[course.gender_allocation])}</Badge>
                  )}
                </div>
              </div>
              <p className="mt-4 line-clamp-1 font-semibold tracking-tight group-hover:text-primary">{course.name}</p>
              <p className="mt-0.5 font-mono text-xs text-muted-foreground">
                <bdi>{course.course_code}</bdi>
              </p>
              <dl className="mt-4 flex flex-col gap-1.5 text-xs text-muted-foreground">
                <div className="flex items-center gap-2">
                  <UserRound className="size-3.5" aria-hidden="true" />
                  <dt className="sr-only">{t("attendance.directory.instructor")}</dt>
                  <dd className="truncate">
                    {course.instructor ? <bdi>{course.instructor}</bdi> : t("attendance.course.noInstructor")}
                  </dd>
                </div>
                <div className="flex items-center gap-2">
                  <CalendarDays className="size-3.5" aria-hidden="true" />
                  <dt className="sr-only">{t("attendance.directory.semester")}</dt>
                  <dd className="truncate">
                    {course.semester_name ? <bdi>{course.semester_name}</bdi> : t("attendance.course.semesterFallback")}
                    {" · "}
                    {course.start_date
                      ? t("attendance.course.weeksFrom", {
                          count: course.semester_weeks,
                          date: formatLongDay(parseDay(course.start_date)),
                        })
                      : t("attendance.course.weeks", { count: course.semester_weeks })}
                  </dd>
                </div>
                <div className="flex items-center gap-2">
                  <Clock className="size-3.5" aria-hidden="true" />
                  <dt className="sr-only">{t("attendance.directory.weeklyHours")}</dt>
                  <dd>
                    {t("attendance.course.hoursPerWeek", { count: course.theory_weekly_hours + course.lab_weekly_hours })}
                    {" · "}
                    {t("attendance.course.creditHours", { count: course.total_credit_hours })}
                  </dd>
                </div>
              </dl>
            </button>
          ))}
        </div>
      )}
    </>
  );
}
