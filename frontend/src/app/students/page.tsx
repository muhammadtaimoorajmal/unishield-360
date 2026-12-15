import type { Metadata } from "next";

import { StudentDirectory } from "./StudentDirectory";

export const metadata: Metadata = { title: "Students" };

export default function StudentsPage() {
  return <StudentDirectory />;
}
