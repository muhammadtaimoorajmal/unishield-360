"use client";

import { useCallback, useEffect, useState } from "react";

import type { MessageKeys } from "@/i18n";
import { apiJson, errorMessage } from "@/lib/api";
import type { Course, CourseAttendanceSummary, StudentSummary, User } from "@/lib/types";

import { ATTENDANCE_API, componentCodes } from "./helpers";

export type EligibilityRow = {
  student: User;
  /** Message key of the component: "Theory" or "Lab" for combined courses, else the course type. */
  component: MessageKeys;
  section: "theory" | "lab" | null;
  summary: CourseAttendanceSummary;
};

/**
 * Eligibility of every enrolled student in one course: one summary request per
 * student, sent in parallel. (A single course-level endpoint arrives with the
 * eligibility engine in Module 24.)
 */
export function useCourseEligibility(course: Course, students: User[] | undefined, version: number) {
  const [state, setState] = useState<{ key: string; rows: EligibilityRow[]; error: string | null } | null>(null);
  const key = students ? `${course.id}:${version}:${students.map((s) => s.id).join(",")}` : null;

  useEffect(() => {
    if (!students || key === null) return;
    let active = true;
    const codes = componentCodes(course);
    Promise.all(
      students.map((student) =>
        apiJson<StudentSummary>(`${ATTENDANCE_API}/students/${student.id}/summary`).then((summary) =>
          codes.flatMap(({ code, label, section }) => {
            const enrolled = !section || !student.enrollment_type || student.enrollment_type === "both" || student.enrollment_type === section;
            const row = summary.courses.find((c) => c.course_code === code);
            return enrolled && row ? [{ student, component: label, section, summary: row }] : [];
          }),
        ),
      ),
    ).then(
      (lists) => {
        if (active) setState({ key, rows: lists.flat(), error: null });
      },
      (error: unknown) => {
        if (active) setState({ key, rows: [], error: errorMessage(error) });
      },
    );
    return () => {
      active = false;
    };
  }, [course, students, key]);

  const current = state && state.key === key ? state : null;
  return { rows: current?.rows, error: current?.error ?? null, loading: key !== null && current === null };
}

/** Enrolled students of a course, reloadable after roster changes. */
export function useRoster(courseId: number) {
  const [state, setState] = useState<{ id: number; version: number; students?: User[]; error: string | null } | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    apiJson<User[]>(`${ATTENDANCE_API}/courses/${courseId}/students`).then(
      (students) => {
        if (active) setState({ id: courseId, version, students, error: null });
      },
      (error: unknown) => {
        if (active) setState((s) => ({ id: courseId, version, students: s?.id === courseId ? s.students : undefined, error: errorMessage(error) }));
      },
    );
    return () => {
      active = false;
    };
  }, [courseId, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  const current = state?.id === courseId ? state : null;
  return {
    students: current?.students,
    error: current?.error ?? null,
    loading: current === null,
    reload,
    version,
  };
}
