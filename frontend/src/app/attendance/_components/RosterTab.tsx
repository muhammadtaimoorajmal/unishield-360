"use client";

import { Search, Trash, UserPlus, UsersRound } from "lucide-react";
import { type FormEvent, useMemo, useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/dialog";
import { Avatar } from "@/components/ui/display";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/form";
import { apiFetch, apiJson, errorMessage } from "@/lib/api";
import type { Course, EnrollmentType, User } from "@/lib/types";

import { ATTENDANCE_API } from "./helpers";

type Props = {
  course: Course;
  roster: { students?: User[]; error: string | null; loading: boolean; reload: () => void };
};

const SECTION_LABEL: Record<EnrollmentType, string> = { both: "Theory + Lab", theory: "Theory", lab: "Lab" };

export function RosterTab({ course, roster }: Props) {
  const [form, setForm] = useState({ name: "", roll_no: "", enrollment_type: "both" as EnrollmentType });
  const [saving, setSaving] = useState(false);
  const [search, setSearch] = useState("");
  const [confirm, confirmDialog] = useConfirm();
  const combined = course.type === "combined";

  const students = useMemo(() => {
    const term = search.trim().toLowerCase();
    const list = roster.students ?? [];
    return term
      ? list.filter((s) => s.name.toLowerCase().includes(term) || (s.student_roll_no ?? "").toLowerCase().includes(term))
      : list;
  }, [roster.students, search]);

  const enroll = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    try {
      await apiJson(`${ATTENDANCE_API}/enrollments/auto`, {
        method: "POST",
        body: JSON.stringify({
          course_id: course.id,
          student_name: form.name.trim(),
          roll_no: form.roll_no.trim(),
          enrollment_type: combined ? form.enrollment_type : "both",
        }),
      });
      toast.success(`${form.name.trim()} enrolled`, {
        description: "Added to the registers of every upcoming class.",
      });
      setForm({ name: "", roll_no: "", enrollment_type: "both" });
      roster.reload();
    } catch (error) {
      toast.error("Could not enroll the student", { description: errorMessage(error) });
    } finally {
      setSaving(false);
    }
  };

  const remove = async (student: User) => {
    const ok = await confirm({
      title: `Remove ${student.name}?`,
      description: "They leave the roster and their attendance records for this course are deleted.",
      confirmLabel: "Remove student",
      tone: "danger",
    });
    if (!ok) return;
    try {
      const response = await apiFetch(`${ATTENDANCE_API}/enrollments/${course.id}/${student.id}`, { method: "DELETE" });
      if (!response.ok) throw new Error(`The server answered ${response.status}`);
      toast.success(`${student.name} removed from ${course.course_code}`);
      roster.reload();
    } catch (error) {
      toast.error("Could not remove the student", { description: errorMessage(error) });
    }
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[340px_minmax(0,1fr)]">
      <Card className="self-start">
        <CardHeader title="Enroll a student" description="Creates the student if the roll number is new." icon={<UserPlus />} />
        <CardBody>
          <form onSubmit={(event) => void enroll(event)} className="flex flex-col gap-4">
            <Field label="Full name">
              <Input required placeholder="Ayesha Khan" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </Field>
            <Field label="Roll number">
              <Input
                required
                placeholder="FA26-BSE-001"
                value={form.roll_no}
                onChange={(e) => setForm({ ...form, roll_no: e.target.value })}
                className="font-mono"
              />
            </Field>
            {combined && (
              <Field label="Sections">
                <Select
                  value={form.enrollment_type}
                  onChange={(e) => setForm({ ...form, enrollment_type: e.target.value as EnrollmentType })}
                >
                  <option value="both">Theory + Lab</option>
                  <option value="theory">Theory only</option>
                  <option value="lab">Lab only</option>
                </Select>
              </Field>
            )}
            <Button type="submit" loading={saving} className="mt-1">
              Enroll student
            </Button>
          </form>
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          title="Roster"
          description={roster.students ? `${roster.students.length} enrolled` : "Loading…"}
          icon={<UsersRound />}
          actions={
            (roster.students?.length ?? 0) > 5 && (
              <div className="relative w-56">
                <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
                <Input
                  type="search"
                  aria-label="Search roster"
                  placeholder="Search name or roll no."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="h-8 pl-8 text-[13px]"
                />
              </div>
            )
          }
        />
        <CardBody className="px-2 pb-2">
          {roster.error && !roster.students ? (
            <ErrorState message={roster.error} onRetry={roster.reload} className="mx-3 mb-3" />
          ) : roster.loading ? (
            <div className="space-y-2 px-3 pb-3">
              {Array.from({ length: 4 }, (_, i) => (
                <Skeleton key={i} className="h-12" />
              ))}
            </div>
          ) : students.length === 0 ? (
            <EmptyState
              className="mx-3 mb-3"
              icon={<UsersRound />}
              title={search ? "No matching students" : "No students enrolled yet"}
              description={search ? undefined : "Enroll students to add them to every class register."}
            />
          ) : (
            <ul className="divide-y divide-border">
              {students.map((student) => (
                <li key={student.id} className="group flex items-center gap-3 rounded-lg px-3 py-2.5 hover:bg-surface-muted/60">
                  <Avatar name={student.name} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{student.name}</p>
                    <p className="truncate font-mono text-xs text-muted-foreground">{student.student_roll_no ?? "—"}</p>
                  </div>
                  {combined && <Badge>{SECTION_LABEL[student.enrollment_type ?? "both"]}</Badge>}
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    onClick={() => void remove(student)}
                    aria-label={`Remove ${student.name}`}
                    className="opacity-60 group-hover:opacity-100 hover:text-danger"
                  >
                    <Trash />
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </CardBody>
      </Card>
      {confirmDialog}
    </div>
  );
}
