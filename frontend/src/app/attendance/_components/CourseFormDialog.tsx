"use client";

import { CalendarDays, Plus, Trash } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Dialog, DialogFormFooter } from "@/components/ui/dialog";
import { Callout } from "@/components/ui/feedback";
import { Field, Input, Label, Select } from "@/components/ui/form";
import { apiJson, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import type { Course, CourseType, GenderAllocation, ScheduleSlot } from "@/lib/types";

import {
  ATTENDANCE_API,
  type CourseForm,
  WEEKDAYS,
  courseToForm,
  emptyCourseForm,
  formToPayload,
  formatLongDay,
  semesterEnd,
} from "./helpers";

type Props = {
  open: boolean;
  /** The course being edited, or null to create one. */
  course: Course | null;
  onClose: () => void;
  onSaved: (course: Course) => void;
};

/** Create or edit a course. Creating one generates its whole timetable and registers. */
export function CourseFormDialog({ open, course, onClose, onSaved }: Props) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      size="lg"
      title={course ? `Edit ${course.course_code}` : "New course"}
      description={
        course
          ? "Changes to the timetable apply to sessions that have not happened yet."
          : "The full semester timetable and attendance registers are generated from these details."
      }
    >
      {/* Keyed so the form resets whenever another course (or a new one) is opened. */}
      {open && <CourseFormBody key={course?.id ?? "new"} course={course} onClose={onClose} onSaved={onSaved} />}
    </Dialog>
  );
}

function CourseFormBody({ course, onClose, onSaved }: Omit<Props, "open">) {
  const [form, setForm] = useState<CourseForm>(() => (course ? courseToForm(course) : emptyCourseForm()));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const hasLab = form.type === "combined";
  const end = semesterEnd(form.start_date, form.semester_weeks);

  const set = <K extends keyof CourseForm>(key: K, value: CourseForm[K]) =>
    setForm((current) => ({ ...current, [key]: value }));

  const setNumber = (key: keyof CourseForm) => (value: string) =>
    set(key, (Number.isFinite(Number.parseInt(value, 10)) ? Number.parseInt(value, 10) : 0) as never);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    if (form.theory_schedule.length === 0 && (!hasLab || form.lab_schedule.length === 0)) {
      setError("Add at least one weekly class to the timetable.");
      return;
    }
    setSaving(true);
    try {
      const saved = await apiJson<Course>(course ? `${ATTENDANCE_API}/courses/${course.id}` : `${ATTENDANCE_API}/courses`, {
        method: course ? "PUT" : "POST",
        body: JSON.stringify(formToPayload(form)),
      });
      toast.success(course ? "Course updated" : "Course created", {
        description: course ? saved.name : `${saved.name}: ${saved.semester_weeks}-week timetable generated.`,
      });
      onSaved(saved);
    } catch (err) {
      setError(errorMessage(err));
      setSaving(false);
    }
  };

  return (
    <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-6">
      {error && <Callout tone="danger">{error}</Callout>}

      <FormSection title="Course">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Course code">
            <Input required placeholder="CS-101" value={form.course_code} onChange={(e) => set("course_code", e.target.value)} />
          </Field>
          <Field label="Instructor">
            <Input required placeholder="Dr. Jane Doe" value={form.instructor} onChange={(e) => set("instructor", e.target.value)} />
          </Field>
          <Field label="Course name" className="sm:col-span-2">
            <Input required placeholder="Database Systems" value={form.name} onChange={(e) => set("name", e.target.value)} />
          </Field>
          <Field label="Components">
            <Select value={form.type} onChange={(e) => set("type", e.target.value as CourseType)}>
              <option value="theory">Theory only</option>
              <option value="combined">Theory + Lab</option>
            </Select>
          </Field>
          <Field label="Section">
            <Select
              value={form.gender_allocation}
              onChange={(e) => set("gender_allocation", e.target.value as GenderAllocation)}
            >
              <option value="mixed">Mixed</option>
              <option value="male">Male only</option>
              <option value="female">Female only</option>
            </Select>
          </Field>
        </div>
      </FormSection>

      <FormSection title="Semester">
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Semester">
            <Input required placeholder="Fall 2026" value={form.semester_name} onChange={(e) => set("semester_name", e.target.value)} />
          </Field>
          <Field label="Start date">
            <Input required type="date" value={form.start_date} onChange={(e) => set("start_date", e.target.value)} />
          </Field>
          <Field label="Length">
            <Select value={String(form.semester_weeks)} onChange={(e) => setNumber("semester_weeks")(e.target.value)}>
              {[8, 12, 14, 16, 18, 20].map((weeks) => (
                <option key={weeks} value={weeks}>
                  {weeks} weeks
                </option>
              ))}
            </Select>
          </Field>
        </div>
        {end && (
          <p className="mt-3 flex items-center gap-2 text-xs text-muted-foreground">
            <CalendarDays className="size-3.5" aria-hidden="true" />
            Runs until <span className="font-medium text-foreground">{formatLongDay(end)}</span>
          </p>
        )}
      </FormSection>

      <FormSection title="Workload">
        <div className={cn("grid gap-4", hasLab ? "grid-cols-2 sm:grid-cols-4" : "grid-cols-2")}>
          <Field label="Theory hours / week">
            <Input type="number" min={0} max={40} required value={form.theory_weekly_hours} onChange={(e) => setNumber("theory_weekly_hours")(e.target.value)} />
          </Field>
          <Field label="Theory credits">
            <Input type="number" min={0} max={20} required value={form.theory_credit_hours} onChange={(e) => setNumber("theory_credit_hours")(e.target.value)} />
          </Field>
          {hasLab && (
            <>
              <Field label="Lab hours / week">
                <Input type="number" min={0} max={40} required value={form.lab_weekly_hours} onChange={(e) => setNumber("lab_weekly_hours")(e.target.value)} />
              </Field>
              <Field label="Lab credits">
                <Input type="number" min={0} max={20} required value={form.lab_credit_hours} onChange={(e) => setNumber("lab_credit_hours")(e.target.value)} />
              </Field>
            </>
          )}
        </div>
        <p className="mt-3 text-xs text-muted-foreground">
          Total:{" "}
          <span className="font-medium text-foreground">
            {form.theory_credit_hours + (hasLab ? form.lab_credit_hours : 0)} credit hours
          </span>
        </p>
      </FormSection>

      <FormSection title="Weekly timetable">
        <ScheduleEditor
          label="Theory classes"
          slots={form.theory_schedule}
          onChange={(slots) => set("theory_schedule", slots)}
          defaultSlot={{ day_of_week: "Monday", start_time: "09:00", end_time: "10:00" }}
        />
        {hasLab && (
          <ScheduleEditor
            className="mt-5"
            label="Lab classes"
            slots={form.lab_schedule}
            onChange={(slots) => set("lab_schedule", slots)}
            defaultSlot={{ day_of_week: "Tuesday", start_time: "14:00", end_time: "17:00" }}
          />
        )}
      </FormSection>

      <DialogFormFooter>
        <Button variant="secondary" onClick={onClose} disabled={saving}>
          Cancel
        </Button>
        <Button type="submit" loading={saving}>
          {course ? "Save changes" : "Create course"}
        </Button>
      </DialogFormFooter>
    </form>
  );
}

function FormSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <fieldset>
      <legend className="mb-3 text-xs font-semibold tracking-[0.06em] text-muted-foreground uppercase">{title}</legend>
      {children}
    </fieldset>
  );
}

function ScheduleEditor({
  label,
  slots,
  onChange,
  defaultSlot,
  className,
}: {
  label: string;
  slots: ScheduleSlot[];
  onChange: (slots: ScheduleSlot[]) => void;
  defaultSlot: ScheduleSlot;
  className?: string;
}) {
  const update = (index: number, patch: Partial<ScheduleSlot>) =>
    onChange(slots.map((slot, i) => (i === index ? { ...slot, ...patch } : slot)));

  return (
    <div className={className}>
      <div className="mb-2 flex items-center justify-between">
        <Label>{label}</Label>
        <Button variant="ghost" size="sm" onClick={() => onChange([...slots, defaultSlot])}>
          <Plus />
          Add class
        </Button>
      </div>
      {slots.length === 0 ? (
        <p className="rounded-lg border border-dashed border-border-strong/70 px-4 py-3 text-sm text-muted-foreground">
          No weekly classes yet.
        </p>
      ) : (
        <ul className="flex flex-col gap-2">
          {slots.map((slot, index) => (
            <li key={index} className="grid grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1fr)_auto] items-center gap-2">
              <Select
                aria-label={`${label} ${index + 1} day`}
                value={slot.day_of_week}
                onChange={(e) => update(index, { day_of_week: e.target.value })}
              >
                {WEEKDAYS.map((day) => (
                  <option key={day}>{day}</option>
                ))}
              </Select>
              <Input
                type="time"
                required
                aria-label={`${label} ${index + 1} start`}
                value={slot.start_time}
                onChange={(e) => update(index, { start_time: e.target.value })}
              />
              <Input
                type="time"
                required
                aria-label={`${label} ${index + 1} end`}
                value={slot.end_time}
                onChange={(e) => update(index, { end_time: e.target.value })}
              />
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={() => onChange(slots.filter((_, i) => i !== index))}
                aria-label={`Remove ${label.toLowerCase()} ${index + 1}`}
                className="hover:text-danger"
              >
                <Trash />
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
