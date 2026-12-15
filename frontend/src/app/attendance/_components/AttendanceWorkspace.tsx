"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { useCurrentUser } from "@/components/auth/AuthProvider";
import { Skeleton } from "@/components/ui/feedback";
import { useI18n } from "@/i18n";
import { isAdmin } from "@/lib/access";
import type { Course } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

import { CourseDirectory } from "./CourseDirectory";
import { CourseFormDialog } from "./CourseFormDialog";
import { CourseWorkspace } from "./CourseWorkspace";
import { ATTENDANCE_API } from "./helpers";

/** Course directory, or one course when the URL names it (?course=ID, so it can be linked). */
export function AttendanceWorkspace() {
  // Subscribes the whole page to the interface language, so it re-renders when it changes.
  useI18n();
  const user = useCurrentUser();
  const router = useRouter();
  const pathname = usePathname();
  const courseParam = useSearchParams().get("course");
  const courses = useApiQuery<Course[]>(`${ATTENDANCE_API}/courses`);
  // Course create, edit and delete are administrator actions (the API enforces this).
  const canManage = isAdmin(user.role);
  const [editor, setEditor] = useState<{ open: boolean; course: Course | null }>({ open: false, course: null });

  const selectedId = courseParam ? Number.parseInt(courseParam, 10) : null;
  const selected = selectedId !== null ? courses.data?.find((c) => c.id === selectedId) : undefined;

  const openCourse = (course: Course | null) =>
    router.push(course ? `${pathname}?course=${course.id}` : pathname, { scroll: true });

  const onSaved = (saved: Course) => {
    setEditor({ open: false, course: null });
    courses.mutate((current) => {
      const list = current ?? [];
      return list.some((c) => c.id === saved.id) ? list.map((c) => (c.id === saved.id ? saved : c)) : [...list, saved];
    });
    if (!selected) openCourse(saved);
  };

  let content: React.ReactNode;
  if (selectedId !== null && courses.loading) {
    content = <Skeleton className="h-64 rounded-xl" />;
  } else if (selected) {
    content = (
      <CourseWorkspace
        key={selected.id}
        course={selected}
        canManage={canManage}
        onBack={() => openCourse(null)}
        onEdit={() => setEditor({ open: true, course: selected })}
        onDeleted={() => {
          courses.mutate((current) => current?.filter((c) => c.id !== selected.id));
          openCourse(null);
        }}
      />
    );
  } else {
    content = (
      <CourseDirectory
        courses={courses}
        canManage={canManage}
        onOpen={openCourse}
        onCreate={() => setEditor({ open: true, course: null })}
      />
    );
  }

  return (
    <>
      {content}
      <CourseFormDialog
        open={editor.open}
        course={editor.course}
        onClose={() => setEditor({ open: false, course: null })}
        onSaved={onSaved}
      />
    </>
  );
}
