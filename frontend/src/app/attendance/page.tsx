import type { Metadata } from "next";
import { Suspense } from "react";

import { Skeleton } from "@/components/ui/feedback";

import { AttendanceWorkspace } from "./_components/AttendanceWorkspace";

export const metadata: Metadata = { title: "Attendance" };

export default function AttendancePage() {
  return (
    // The workspace reads ?course=, which needs a Suspense boundary when prerendered.
    <Suspense fallback={<Skeleton className="h-64 rounded-xl" />}>
      <AttendanceWorkspace />
    </Suspense>
  );
}
