"use client";

import { BookOpen, GraduationCap, Search } from "lucide-react";
import { useMemo, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Avatar, PageHeader, ProgressBar } from "@/components/ui/display";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Input } from "@/components/ui/form";
import { Segmented } from "@/components/ui/segmented";
import { cn } from "@/lib/cn";
import { formatPercent } from "@/lib/format";
import { eligibilityStyle } from "@/lib/labels";
import type { StudentSummary, User } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

type GenderFilter = "all" | "male" | "female";

const NO_STUDENTS: User[] = [];

export function StudentDirectory() {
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
      <PageHeader title="Students" description="Every student on record. Open a student to see their attendance in each course." />

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div className="relative w-full max-w-sm">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
          <Input
            type="search"
            placeholder="Search by name, roll number or department"
            aria-label="Search students"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>
        <Segmented
          label="Gender"
          size="sm"
          value={gender}
          onChange={setGender}
          options={[
            { value: "all", label: "All", count: all.length },
            { value: "male", label: "Male", count: all.filter((s) => s.gender === "male").length },
            { value: "female", label: "Female", count: all.filter((s) => s.gender === "female").length },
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
            title={all.length === 0 ? "No students yet" : "No matching students"}
            description={all.length === 0 ? "Students are added when they are enrolled in a course." : "Try another search or filter."}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead>
                <tr className="border-b border-border bg-surface-muted/60 text-left text-xs text-muted-foreground">
                  <th scope="col" className="px-5 py-2.5 font-medium">Student</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Roll number</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Gender</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Department</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Semester</th>
                  <th scope="col" className="px-5 py-2.5 text-right font-medium">Portal access</th>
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
                        className="flex items-center gap-3 text-left"
                      >
                        <Avatar name={student.name} className="size-7 text-[11px]" />
                        <span className="font-medium hover:text-primary">{student.name}</span>
                      </button>
                    </td>
                    <td className="px-3 py-2.5 font-mono text-xs">{student.student_roll_no ?? "—"}</td>
                    <td className="px-3 py-2.5 capitalize">{student.gender ?? <span className="text-muted-foreground">—</span>}</td>
                    <td className="px-3 py-2.5">{student.department ?? <span className="text-muted-foreground">—</span>}</td>
                    <td className="px-3 py-2.5">
                      {[student.semester, student.section].filter(Boolean).join(" · ") || <span className="text-muted-foreground">—</span>}
                    </td>
                    <td className="px-5 py-2.5 text-right">
                      <Badge tone={student.can_sign_in ? "success" : "neutral"}>{student.can_sign_in ? "Can sign in" : "No account"}</Badge>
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
          Showing {visible.length} of {all.length} students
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
    return <EmptyState icon={<BookOpen />} title="Not enrolled in any course" />;
  }
  return (
    <ul className="flex flex-col gap-2">
      {courses.map((course) => {
        const style = eligibilityStyle(course.eligibility);
        return (
          <li key={course.course_code} className="rounded-lg border border-border p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="font-medium">{course.course}</p>
                <p className="text-xs text-muted-foreground">
                  <span className="font-mono">{course.course_code}</span> · {course.instructor}
                </p>
              </div>
              <Badge tone={style.tone} dot>
                {course.eligibility}
              </Badge>
            </div>
            <div className="mt-3 flex items-center gap-3">
              <ProgressBar value={course.percentage} barClassName={style.bar} className="flex-1" />
              <span className={cn("tabular w-12 text-right text-sm font-semibold", style.text)}>{formatPercent(course.percentage)}</span>
            </div>
            <p className="tabular mt-2 text-xs text-muted-foreground">
              {course.attended} attended · {course.absent} absent · {course.total_conducted} held · {course.pending_sessions} upcoming
            </p>
          </li>
        );
      })}
    </ul>
  );
}
