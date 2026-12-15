import { type MessageKeys, intlLocale } from "@/i18n";
import type { ClassSession, Course, CourseType, GenderAllocation, ScheduleSlot } from "@/lib/types";

/** Weekday values the API expects (always English); only their display is translated. */
export const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"] as const;

export type Weekday = (typeof WEEKDAYS)[number];

export const WEEKDAY_LABEL: Record<Weekday, MessageKeys> = {
  Monday: "attendance.weekdays.monday",
  Tuesday: "attendance.weekdays.tuesday",
  Wednesday: "attendance.weekdays.wednesday",
  Thursday: "attendance.weekdays.thursday",
  Friday: "attendance.weekdays.friday",
  Saturday: "attendance.weekdays.saturday",
  Sunday: "attendance.weekdays.sunday",
};

/** Message keys of course types (also used for session types: "theory" and "lab"). */
export const COURSE_TYPE_LABEL: Record<CourseType, MessageKeys> = {
  theory: "attendance.courseType.theory",
  lab: "attendance.courseType.lab",
  combined: "attendance.courseType.combined",
};

export const GENDER_ALLOCATION_LABEL: Record<GenderAllocation, MessageKeys> = {
  mixed: "attendance.genderAllocation.mixed",
  male: "attendance.genderAllocation.male",
  female: "attendance.genderAllocation.female",
};

export const ATTENDANCE_API = "/api/v1/attendance_module";

/** "2026-03-02" → Date at local midnight (no time-zone shift). */
export function parseDay(isoDate: string): Date {
  const [year, month, day] = isoDate.slice(0, 10).split("-").map(Number);
  return new Date(year, month - 1, day);
}

/** Last day of a semester that starts on `start` and runs `weeks` weeks. */
export function semesterEnd(start: string, weeks: number): Date | null {
  if (!start || !weeks) return null;
  const end = parseDay(start);
  end.setDate(end.getDate() + weeks * 7 - 1);
  return end;
}

export function formatLongDay(date: Date): string {
  return date.toLocaleDateString(intlLocale(), { weekday: "short", month: "short", day: "numeric", year: "numeric" });
}

/** Sessions grouped by teaching week (week 1 is the week the semester starts in). */
export function groupByWeek(course: Course, sessions: ClassSession[]): { week: number; sessions: ClassSession[] }[] {
  const sorted = [...sessions].sort((a, b) =>
    a.date === b.date ? a.start_time.localeCompare(b.start_time) : a.date.localeCompare(b.date),
  );
  const anchor = parseDay(course.start_date ?? sorted[0]?.date ?? new Date().toISOString());
  // Monday of the starting week.
  anchor.setDate(anchor.getDate() - ((anchor.getDay() + 6) % 7));
  const groups = new Map<number, ClassSession[]>();
  for (const session of sorted) {
    const days = Math.round((parseDay(session.date).getTime() - anchor.getTime()) / 86_400_000);
    const week = Math.floor(days / 7) + 1;
    groups.set(week, [...(groups.get(week) ?? []), session]);
  }
  return [...groups.entries()].sort(([a], [b]) => a - b).map(([week, list]) => ({ week, sessions: list }));
}

/** Course code of each eligibility component: combined courses report "-T" and "-L" separately. */
export function componentCodes(course: Course): { label: MessageKeys; code: string; section: "theory" | "lab" | null }[] {
  if (course.type === "combined") {
    return [
      { label: COURSE_TYPE_LABEL.theory, code: `${course.course_code}-T`, section: "theory" },
      { label: COURSE_TYPE_LABEL.lab, code: `${course.course_code}-L`, section: "lab" },
    ];
  }
  return [{ label: COURSE_TYPE_LABEL[course.type], code: course.course_code, section: null }];
}

export function toTimeInput(value: string): string {
  return value.slice(0, 5);
}

export type CourseForm = {
  course_code: string;
  name: string;
  instructor: string;
  type: CourseType;
  gender_allocation: GenderAllocation;
  semester_name: string;
  semester_weeks: number;
  start_date: string;
  theory_weekly_hours: number;
  lab_weekly_hours: number;
  theory_credit_hours: number;
  lab_credit_hours: number;
  theory_schedule: ScheduleSlot[];
  lab_schedule: ScheduleSlot[];
};

export function emptyCourseForm(): CourseForm {
  return {
    course_code: "",
    name: "",
    instructor: "",
    type: "theory",
    gender_allocation: "mixed",
    semester_name: "",
    semester_weeks: 16,
    start_date: "",
    theory_weekly_hours: 3,
    lab_weekly_hours: 0,
    theory_credit_hours: 3,
    lab_credit_hours: 0,
    theory_schedule: [{ day_of_week: "Monday", start_time: "09:00", end_time: "10:00" }],
    lab_schedule: [],
  };
}

export function courseToForm(course: Course): CourseForm {
  return {
    course_code: course.course_code,
    name: course.name,
    instructor: course.instructor ?? "",
    type: course.type,
    gender_allocation: course.gender_allocation,
    semester_name: course.semester_name ?? "",
    semester_weeks: course.semester_weeks,
    start_date: (course.start_date ?? "").slice(0, 10),
    theory_weekly_hours: course.theory_weekly_hours,
    lab_weekly_hours: course.lab_weekly_hours,
    theory_credit_hours: course.theory_credit_hours,
    lab_credit_hours: course.lab_credit_hours,
    theory_schedule: course.theory_schedule.map((slot) => ({
      ...slot,
      start_time: toTimeInput(slot.start_time),
      end_time: toTimeInput(slot.end_time),
    })),
    lab_schedule: course.lab_schedule.map((slot) => ({
      ...slot,
      start_time: toTimeInput(slot.start_time),
      end_time: toTimeInput(slot.end_time),
    })),
  };
}

/** The request body for POST/PUT /courses. */
export function formToPayload(form: CourseForm) {
  const hasLab = form.type === "combined";
  return {
    ...form,
    course_code: form.course_code.trim(),
    name: form.name.trim(),
    instructor: form.instructor.trim(),
    semester_name: form.semester_name.trim(),
    lab_weekly_hours: hasLab ? form.lab_weekly_hours : 0,
    lab_credit_hours: hasLab ? form.lab_credit_hours : 0,
    total_credit_hours: form.theory_credit_hours + (hasLab ? form.lab_credit_hours : 0),
    lab_schedule: hasLab ? form.lab_schedule : [],
  };
}
