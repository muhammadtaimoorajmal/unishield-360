"use client";

import { ArrowLeft, CalendarDays, ChartColumn, Pencil, Trash, UsersRound } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/dialog";
import { Segmented } from "@/components/ui/segmented";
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
      title: `Delete ${course.course_code}?`,
      description: "The course, its timetable, enrollments and all attendance records are deleted permanently.",
      confirmLabel: "Delete course",
      tone: "danger",
    });
    if (!ok) return;
    try {
      const response = await apiFetch(`${ATTENDANCE_API}/courses/${course.id}`, { method: "DELETE" });
      if (!response.ok) throw new Error(`The server answered ${response.status}`);
      toast.success(`${course.course_code} deleted`);
      onDeleted();
    } catch (error) {
      toast.error("Could not delete the course", { description: errorMessage(error) });
    }
  };

  return (
    <>
      <div className="mb-6">
        <Button variant="ghost" size="sm" onClick={onBack} className="-ml-2 mb-3">
          <ArrowLeft />
          All courses
        </Button>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-sm font-semibold text-primary">{course.course_code}</span>
              <Badge tone="primary">{COURSE_TYPE_LABEL[course.type]}</Badge>
              <Badge>{GENDER_ALLOCATION_LABEL[course.gender_allocation]}</Badge>
            </div>
            <h1 className="mt-1.5 text-2xl font-semibold tracking-tight">{course.name}</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              {course.instructor ?? "No instructor"} · {course.semester_name ?? "Semester"}
              {course.start_date && end && ` · ${formatLongDay(parseDay(course.start_date))} – ${formatLongDay(end)}`}
            </p>
          </div>
          {canManage && (
            <div className="flex gap-2">
              <Button variant="secondary" size="sm" onClick={onEdit}>
                <Pencil />
                Edit
              </Button>
              <Button variant="danger-soft" size="sm" onClick={() => void remove()}>
                <Trash />
                Delete
              </Button>
            </div>
          )}
        </div>
        <Segmented
          className="mt-5"
          label="Course sections"
          value={tab}
          onChange={setTab}
          options={[
            { value: "sessions", label: "Sessions", icon: <CalendarDays /> },
            { value: "roster", label: "Roster", icon: <UsersRound />, count: roster.students?.length },
            { value: "eligibility", label: "Eligibility", icon: <ChartColumn /> },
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
