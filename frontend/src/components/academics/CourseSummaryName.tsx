"use client";

import { useI18n } from "@/i18n";
import type { CourseAttendanceSummary } from "@/lib/types";

/**
 * A course in an attendance summary, e.g. "Database Systems (Theory)", with the course
 * name kept in its own direction inside Urdu text.
 */
export function CourseSummaryName({ summary }: { summary: CourseAttendanceSummary }) {
  const { t, rich } = useI18n();
  const name = <bdi>{summary.course_name ?? summary.course}</bdi>;
  if (!summary.component) return name;
  return rich("labels.courseComponent", { course: name, component: t(`labels.component.${summary.component}`) });
}
