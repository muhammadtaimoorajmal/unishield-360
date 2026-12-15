"use client";

import { ArrowLeft, CalendarDays, ChartColumn, Pencil, Trash, UsersRound } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/dialog";
import { Segmented } from "@/components/ui/segmented";
import { useI18n } from "@/i18n";
import { apiFetch, errorMessage } from "@/lib/api";
import type { Course } from "@/lib/types";

import { EligibilityTab } from "./EligibilityTab";
import { RosterTab } from "./RosterTab";
import { SessionsTab } from "./SessionsTab";
import { ATTENDANCE_API, COURSE_TYPE_LABEL, GENDER_ALLOCATION_LABEL, formatLongDay, parseDay, semesterEnd } from "./helpers";
import { useCourseEligibility, useRoster } from "./use-course-data";

type Tab = "sessions" | "roster" | "eligibility";

type Props = {
  course: Course;
  canManage: boolean;
  onBack: () => void;
  onEdit: () => void;
  onDeleted: () => void;
};

export function CourseWorkspace({ course, canManage, onBack, onEdit, onDeleted }: Props) {
  const { t, rich } = useI18n();
  const [tab, setTab] = useState<Tab>("sessions");
  const [attendanceVersion, setAttendanceVersion] = useState(0);
  const [confirm, confirmDialog] = useConfirm();
  const roster = useRoster(course.id);
  // One request per student: only while the eligibility tab is open.
  const eligibility = useCourseEligibility(
    course,
    tab === "eligibility" ? roster.students : undefined,
    attendanceVersion + roster.version,
  );
  const end = course.start_date ? semesterEnd(course.start_date, course.semester_weeks) : null;

  const remove = async () => {
    const ok = await confirm({
      title: rich("attendance.workspace.deleteTitle", { code: <bdi>{course.course_code}</bdi> }),
      description: t("attendance.workspace.deleteDescription"),
      confirmLabel: t("attendance.workspace.deleteConfirm"),
      tone: "danger",
    });
    if (!ok) return;
    try {
      const response = await apiFetch(`${ATTENDANCE_API}/courses/${course.id}`, { method: "DELETE" });
      if (!response.ok) throw new Error(t("common.errors.requestFailed", { status: String(response.status) }));
      toast.success(t("attendance.workspace.deleted", { code: course.course_code }));
      onDeleted();
    } catch (error) {
      toast.error(t("attendance.workspace.deleteFailed"), { description: errorMessage(error) });
    }
  };

  return (
    <>
      <div className="mb-6">
        <Button variant="ghost" size="sm" onClick={onBack} className="-ms-2 mb-3">
          <ArrowLeft className="rtl:-scale-x-100" />
          {t("attendance.workspace.allCourses")}
        </Button>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <bdi className="font-mono text-sm font-semibold text-primary">{course.course_code}</bdi>
              <Badge tone="primary">{t(COURSE_TYPE_LABEL[course.type])}</Badge>
              <Badge>{t(GENDER_ALLOCATION_LABEL[course.gender_allocation])}</Badge>
            </div>
            <h1 className="mt-1.5 text-2xl font-semibold tracking-tight">{course.name}</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              {course.instructor ? <bdi>{course.instructor}</bdi> : t("attendance.course.noInstructor")}
              {" · "}
              {course.semester_name ? <bdi>{course.semester_name}</bdi> : t("attendance.course.semesterFallback")}
              {course.start_date && end && (
                <>
                  {" · "}
                  {t("attendance.course.dateRange", {
                    start: formatLongDay(parseDay(course.start_date)),
                    end: formatLongDay(end),
                  })}
                </>
              )}
            </p>
          </div>
          {canManage && (
            <div className="flex gap-2">
              <Button variant="secondary" size="sm" onClick={onEdit}>
                <Pencil />
                {t("common.actions.edit")}
              </Button>
              <Button variant="danger-soft" size="sm" onClick={() => void remove()}>
                <Trash />
                {t("common.actions.delete")}
              </Button>
            </div>
          )}
        </div>
        <Segmented
          className="mt-5"
          label={t("attendance.workspace.sectionsLabel")}
          value={tab}
          onChange={setTab}
          options={[
            { value: "sessions", label: t("attendance.workspace.tabs.sessions"), icon: <CalendarDays /> },
            {
              value: "roster",
              label: t("attendance.workspace.tabs.roster"),
              icon: <UsersRound />,
              count: roster.students?.length,
            },
            { value: "eligibility", label: t("attendance.workspace.tabs.eligibility"), icon: <ChartColumn /> },
          ]}
        />
      </div>

      {tab === "sessions" && (
        <SessionsTab course={course} onAttendanceChanged={() => setAttendanceVersion((v) => v + 1)} />
      )}
      {tab === "roster" && <RosterTab course={course} roster={roster} />}
      {tab === "eligibility" && (
        <EligibilityTab course={course} rows={eligibility.rows} error={eligibility.error ?? roster.error} loading={eligibility.loading || roster.loading} />
      )}
      {confirmDialog}
    </>
  );
}
