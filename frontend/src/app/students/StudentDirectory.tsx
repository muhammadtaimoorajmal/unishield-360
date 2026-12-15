"use client";

import { BookOpen, GraduationCap, Search } from "lucide-react";
import { useMemo, useState } from "react";

import { CourseSummaryName } from "@/components/academics/CourseSummaryName";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Avatar, PageHeader, ProgressBar } from "@/components/ui/display";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Input } from "@/components/ui/form";
import { Segmented } from "@/components/ui/segmented";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { formatPercent } from "@/lib/format";
import { eligibilityStyle, instructorLabel } from "@/lib/labels";
import type { StudentSummary, User } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

type GenderFilter = "all" | "male" | "female";

const NO_STUDENTS: User[] = [];

export function StudentDirectory() {
  const { t } = useI18n();
  const students = useApiQuery<User[]>("/api/v1/attendance_module/users?role=student");
  const [search, setSearch] = useState("");
  const [gender, setGender] = useState<GenderFilter>("all");
  const [openId, setOpenId] = useState<number | null>(null);

  const all = students.data ?? NO_STUDENTS;
  const visible = useMemo(() => {
    const term = search.trim().toLowerCase();
    return all
      .filter((s) => gender === "all" || s.gender === gender)
      .filter(
        (s) =>
          !term ||
          [s.name, s.student_roll_no ?? "", s.department ?? "", s.email ?? ""].some((v) => v.toLowerCase().includes(term)),
      );
  }, [all, search, gender]);
  const open = all.find((s) => s.id === openId) ?? null;

  return (
    <>
      <PageHeader title={t("students.title")} description={t("students.description")} />

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div className="relative w-full max-w-sm">
          <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
          <Input
            type="search"
            placeholder={t("students.search.placeholder")}
            aria-label={t("students.search.label")}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="ps-9"
          />
        </div>
        <Segmented
          label={t("students.filter.gender")}
          size="sm"
          value={gender}
          onChange={setGender}
          options={[
            { value: "all", label: t("common.state.all"), count: all.length },
            { value: "male", label: t("common.gender.male"), count: all.filter((s) => s.gender === "male").length },
            { value: "female", label: t("common.gender.female"), count: all.filter((s) => s.gender === "female").length },
          ]}
        />
      </div>

      <Card className="overflow-hidden">
        {students.error && !students.data ? (
          <ErrorState message={students.error} onRetry={students.reload} className="m-5" />
        ) : students.loading ? (
          <div className="space-y-2 p-5">
            {Array.from({ length: 8 }, (_, i) => (
              <Skeleton key={i} className="h-11" />
            ))}
          </div>
        ) : visible.length === 0 ? (
          <EmptyState
            className="m-5"
            icon={<GraduationCap />}
            title={all.length === 0 ? t("students.empty.noneTitle") : t("students.empty.noMatchTitle")}
            description={all.length === 0 ? t("students.empty.noneDescription") : t("students.empty.noMatchDescription")}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead>
                <tr className="border-b border-border bg-surface-muted/60 text-start text-xs text-muted-foreground">
                  <th scope="col" className="px-5 py-2.5 font-medium">{t("students.table.student")}</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">{t("students.table.rollNo")}</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">{t("students.table.gender")}</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">{t("students.table.department")}</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">{t("students.table.semester")}</th>
                  <th scope="col" className="px-5 py-2.5 text-end font-medium">{t("students.table.portalAccess")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {visible.map((student) => (
                  <tr
                    key={student.id}
                    className="cursor-pointer hover:bg-surface-muted/50"
                    onClick={() => setOpenId(student.id)}
                  >
                    <td className="px-5 py-2.5">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setOpenId(student.id);
                        }}
                        className="flex items-center gap-3 text-start"
                      >
                        <Avatar name={student.name} className="size-7 text-[11px]" />
                        <span className="font-medium hover:text-primary">{student.name}</span>
                      </button>
                    </td>
                    <td className="px-3 py-2.5 font-mono text-xs">
                      <bdi>{student.student_roll_no ?? "—"}</bdi>
                    </td>
                    <td className="px-3 py-2.5">
                      {student.gender ? t(`common.gender.${student.gender}`) : <span className="text-muted-foreground">—</span>}
                    </td>
                    <td className="px-3 py-2.5">{student.department ?? <span className="text-muted-foreground">—</span>}</td>
                    <td className="px-3 py-2.5">
                      {[student.semester, student.section].filter(Boolean).join(" · ") || <span className="text-muted-foreground">—</span>}
                    </td>
                    <td className="px-5 py-2.5 text-end">
                      <Badge tone={student.can_sign_in ? "success" : "neutral"}>
                        {student.can_sign_in ? t("students.access.canSignIn") : t("students.access.noAccount")}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {visible.length > 0 && (
        <p className="mt-3 text-xs text-muted-foreground">
          {t("students.showing", { shown: visible.length, count: all.length })}
        </p>
      )}

      <Dialog
        open={open !== null}
        onClose={() => setOpenId(null)}
        size="lg"
        title={open?.name ?? ""}
        description={open ? [open.student_roll_no, open.department].filter(Boolean).join(" · ") || undefined : undefined}
      >
        {open && <StudentAttendance student={open} />}
      </Dialog>
    </>
  );
}

function StudentAttendance({ student }: { student: User }) {
  const { t } = useI18n();
  const summary = useApiQuery<StudentSummary>(`/api/v1/attendance_module/students/${student.id}/summary`);
  if (summary.error && !summary.data) return <ErrorState message={summary.error} onRetry={summary.reload} />;
  if (summary.loading) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-16" />
        <Skeleton className="h-16" />
      </div>
    );
  }
  const courses = summary.data?.courses ?? [];
  if (courses.length === 0) {
    return <EmptyState icon={<BookOpen />} title={t("students.attendance.notEnrolled")} />;
  }
  return (
    <ul className="flex flex-col gap-2">
      {courses.map((course) => {
        const style = eligibilityStyle(course.eligibility);
        return (
          <li key={course.course_code} className="rounded-lg border border-border p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="font-medium">
                  <CourseSummaryName summary={course} />
                </p>
                <p className="text-xs text-muted-foreground">
                  <bdi className="font-mono">{course.course_code}</bdi> · <bdi>{instructorLabel(t, course.instructor)}</bdi>
                </p>
              </div>
              <Badge tone={style.tone} dot>
                {style.label ? t(style.label) : course.eligibility}
              </Badge>
            </div>
            <div className="mt-3 flex items-center gap-3">
              <ProgressBar value={course.percentage} barClassName={style.bar} className="flex-1" />
              <span className={cn("tabular w-12 text-end text-sm font-semibold", style.text)}>{formatPercent(course.percentage)}</span>
            </div>
            <p className="tabular mt-2 text-xs text-muted-foreground">
              {t("students.attendance.counts", {
                attended: course.attended,
                absent: course.absent,
                held: course.total_conducted,
                upcoming: course.pending_sessions,
              })}
            </p>
          </li>
        );
      })}
    </ul>
  );
}
