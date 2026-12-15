"use client";

import { CalendarDays, Plus, Trash } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Dialog, DialogFormFooter } from "@/components/ui/dialog";
import { Callout } from "@/components/ui/feedback";
import { Field, Input, Label, Select } from "@/components/ui/form";
import { useI18n } from "@/i18n";
import { apiJson, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import type { Course, CourseType, GenderAllocation, ScheduleSlot } from "@/lib/types";

import {
  ATTENDANCE_API,
  type CourseForm,
  WEEKDAYS,
  WEEKDAY_LABEL,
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
  const { t, rich } = useI18n();
  return (
    <Dialog
      open={open}
      onClose={onClose}
      size="lg"
      title={
        course
          ? rich("attendance.form.titleEdit", { code: <bdi>{course.course_code}</bdi> })
          : t("attendance.form.titleNew")
      }
      description={course ? t("attendance.form.descriptionEdit") : t("attendance.form.descriptionNew")}
    >
      {/* Keyed so the form resets whenever another course (or a new one) is opened. */}
      {open && <CourseFormBody key={course?.id ?? "new"} course={course} onClose={onClose} onSaved={onSaved} />}
    </Dialog>
  );
}

function CourseFormBody({ course, onClose, onSaved }: Omit<Props, "open">) {
  const { t, rich } = useI18n();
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
      setError(t("attendance.form.noSlots"));
      return;
    }
    setSaving(true);
    try {
      const saved = await apiJson<Course>(course ? `${ATTENDANCE_API}/courses/${course.id}` : `${ATTENDANCE_API}/courses`, {
        method: course ? "PUT" : "POST",
        body: JSON.stringify(formToPayload(form)),
      });
      toast.success(course ? t("attendance.form.updated") : t("attendance.form.created"), {
        description: course
          ? saved.name
          : t("attendance.form.createdDescription", { name: saved.name, count: saved.semester_weeks }),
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

      <FormSection title={t("attendance.form.sections.course")}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t("attendance.form.courseCode")}>
            <Input required dir="ltr" placeholder="CS-101" value={form.course_code} onChange={(e) => set("course_code", e.target.value)} />
          </Field>
          <Field label={t("attendance.form.instructor")}>
            <Input required placeholder={t("attendance.form.instructorPlaceholder")} value={form.instructor} onChange={(e) => set("instructor", e.target.value)} />
          </Field>
          <Field label={t("attendance.form.courseName")} className="sm:col-span-2">
            <Input required placeholder={t("attendance.form.courseNamePlaceholder")} value={form.name} onChange={(e) => set("name", e.target.value)} />
          </Field>
          <Field label={t("attendance.form.components")}>
            <Select value={form.type} onChange={(e) => set("type", e.target.value as CourseType)}>
              <option value="theory">{t("attendance.form.theoryOnly")}</option>
              <option value="combined">{t("attendance.courseType.combined")}</option>
            </Select>
          </Field>
          <Field label={t("attendance.form.section")}>
            <Select
              value={form.gender_allocation}
              onChange={(e) => set("gender_allocation", e.target.value as GenderAllocation)}
            >
              <option value="mixed">{t("attendance.genderAllocation.mixed")}</option>
              <option value="male">{t("attendance.genderAllocation.male")}</option>
              <option value="female">{t("attendance.genderAllocation.female")}</option>
            </Select>
          </Field>
        </div>
      </FormSection>

      <FormSection title={t("attendance.form.sections.semester")}>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label={t("attendance.form.semester")}>
            <Input required placeholder={t("attendance.form.semesterPlaceholder")} value={form.semester_name} onChange={(e) => set("semester_name", e.target.value)} />
          </Field>
          <Field label={t("attendance.form.startDate")}>
            <Input required type="date" dir="ltr" value={form.start_date} onChange={(e) => set("start_date", e.target.value)} />
          </Field>
          <Field label={t("attendance.form.length")}>
            <Select value={String(form.semester_weeks)} onChange={(e) => setNumber("semester_weeks")(e.target.value)}>
              {[8, 12, 14, 16, 18, 20].map((weeks) => (
                <option key={weeks} value={weeks}>
                  {t("attendance.course.weeks", { count: weeks })}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        {end && (
          <p className="mt-3 flex items-center gap-2 text-xs text-muted-foreground">
            <CalendarDays className="size-3.5" aria-hidden="true" />
            <span>
              {rich("attendance.form.runsUntil", {
                date: <span className="font-medium text-foreground">{formatLongDay(end)}</span>,
              })}
            </span>
          </p>
        )}
      </FormSection>

      <FormSection title={t("attendance.form.sections.workload")}>
        <div className={cn("grid gap-4", hasLab ? "grid-cols-2 sm:grid-cols-4" : "grid-cols-2")}>
          <Field label={t("attendance.form.theoryHours")}>
            <Input type="number" dir="ltr" min={0} max={40} required value={form.theory_weekly_hours} onChange={(e) => setNumber("theory_weekly_hours")(e.target.value)} />
          </Field>
          <Field label={t("attendance.form.theoryCredits")}>
            <Input type="number" dir="ltr" min={0} max={20} required value={form.theory_credit_hours} onChange={(e) => setNumber("theory_credit_hours")(e.target.value)} />
          </Field>
          {hasLab && (
            <>
              <Field label={t("attendance.form.labHours")}>
                <Input type="number" dir="ltr" min={0} max={40} required value={form.lab_weekly_hours} onChange={(e) => setNumber("lab_weekly_hours")(e.target.value)} />
              </Field>
              <Field label={t("attendance.form.labCredits")}>
                <Input type="number" dir="ltr" min={0} max={20} required value={form.lab_credit_hours} onChange={(e) => setNumber("lab_credit_hours")(e.target.value)} />
              </Field>
            </>
          )}
        </div>
        <p className="mt-3 text-xs text-muted-foreground">
          {rich("attendance.form.total", {
            value: (
              <span className="font-medium text-foreground">
                {t("attendance.course.creditHours", {
                  count: form.theory_credit_hours + (hasLab ? form.lab_credit_hours : 0),
                })}
              </span>
            ),
          })}
        </p>
      </FormSection>

      <FormSection title={t("attendance.form.sections.timetable")}>
        <ScheduleEditor
          label={t("attendance.form.theoryClasses")}
          slots={form.theory_schedule}
          onChange={(slots) => set("theory_schedule", slots)}
          defaultSlot={{ day_of_week: "Monday", start_time: "09:00", end_time: "10:00" }}
        />
        {hasLab && (
          <ScheduleEditor
            className="mt-5"
            label={t("attendance.form.labClasses")}
            slots={form.lab_schedule}
            onChange={(slots) => set("lab_schedule", slots)}
            defaultSlot={{ day_of_week: "Tuesday", start_time: "14:00", end_time: "17:00" }}
          />
        )}
      </FormSection>

      <DialogFormFooter>
        <Button variant="secondary" onClick={onClose} disabled={saving}>
          {t("common.actions.cancel")}
        </Button>
        <Button type="submit" loading={saving}>
          {course ? t("common.actions.saveChanges") : t("attendance.form.createCourse")}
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
  const { t } = useI18n();
  const update = (index: number, patch: Partial<ScheduleSlot>) =>
    onChange(slots.map((slot, i) => (i === index ? { ...slot, ...patch } : slot)));

  return (
    <div className={className}>
      <div className="mb-2 flex items-center justify-between">
        <Label>{label}</Label>
        <Button variant="ghost" size="sm" onClick={() => onChange([...slots, defaultSlot])}>
          <Plus />
          {t("attendance.form.addClass")}
        </Button>
      </div>
      {slots.length === 0 ? (
        <p className="rounded-lg border border-dashed border-border-strong/70 px-4 py-3 text-sm text-muted-foreground">
          {t("attendance.form.noClasses")}
        </p>
      ) : (
        <ul className="flex flex-col gap-2">
          {slots.map((slot, index) => (
            <li key={index} className="grid grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1fr)_auto] items-center gap-2">
              <Select
                aria-label={t("attendance.form.slotDay", { label, number: index + 1 })}
                value={slot.day_of_week}
                onChange={(e) => update(index, { day_of_week: e.target.value })}
              >
                {WEEKDAYS.map((day) => (
                  <option key={day} value={day}>
                    {t(WEEKDAY_LABEL[day])}
                  </option>
                ))}
              </Select>
              <Input
                type="time"
                dir="ltr"
                required
                aria-label={t("attendance.form.slotStart", { label, number: index + 1 })}
                value={slot.start_time}
                onChange={(e) => update(index, { start_time: e.target.value })}
              />
              <Input
                type="time"
                dir="ltr"
                required
                aria-label={t("attendance.form.slotEnd", { label, number: index + 1 })}
                value={slot.end_time}
                onChange={(e) => update(index, { end_time: e.target.value })}
              />
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={() => onChange(slots.filter((_, i) => i !== index))}
                aria-label={t("attendance.form.slotRemove", { label, number: index + 1 })}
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
