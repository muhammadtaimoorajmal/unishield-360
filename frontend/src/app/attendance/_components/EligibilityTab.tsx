"use client";

import { ChartColumn, Search } from "lucide-react";
import { useMemo, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Avatar, ProgressBar, StatCard } from "@/components/ui/display";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Input } from "@/components/ui/form";
import { Segmented } from "@/components/ui/segmented";
import { cn } from "@/lib/cn";
import { formatPercent } from "@/lib/format";
import { eligibilityStyle } from "@/lib/labels";
import type { Course } from "@/lib/types";

import type { EligibilityRow } from "./use-course-data";

type Props = {
  course: Course;
  rows: EligibilityRow[] | undefined;
  error: string | null;
  loading: boolean;
};

type Band = "all" | "Eligible" | "At Risk" | "Not Eligible";

export function EligibilityTab({ course, rows, error, loading }: Props) {
  const combined = course.type === "combined";
  const [section, setSection] = useState<"theory" | "lab">("theory");
  const [band, setBand] = useState<Band>("all");
  const [search, setSearch] = useState("");

  const inSection = useMemo(
    () => (rows ?? []).filter((row) => !combined || row.section === section),
    [rows, combined, section],
  );
  const count = (label: Band) => inSection.filter((row) => row.summary.eligibility === label).length;
  const visible = useMemo(() => {
    const term = search.trim().toLowerCase();
    return inSection
      .filter((row) => band === "all" || row.summary.eligibility === band)
      .filter(
        (row) =>
          !term ||
          row.student.name.toLowerCase().includes(term) ||
          (row.student.student_roll_no ?? "").toLowerCase().includes(term),
      )
      .sort((a, b) => a.summary.percentage - b.summary.percentage);
  }, [inSection, band, search]);

  if (error && !rows) return <ErrorState message={error} />;

  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard label="Eligible" value={count("Eligible")} tone="success" hint="75% or more" loading={loading} />
        <StatCard label="At risk" value={count("At Risk")} tone="warning" hint="65% to 75%" loading={loading} />
        <StatCard label="Not eligible" value={count("Not Eligible")} tone="danger" hint="Below 65%" loading={loading} />
      </div>

      <Card>
        <CardHeader
          title="Exam eligibility"
          description="Based on completed classes. Sorted with the lowest attendance first."
          icon={<ChartColumn />}
          actions={
            combined && (
              <Segmented
                label="Section"
                size="sm"
                value={section}
                onChange={setSection}
                options={[
                  { value: "theory", label: "Theory" },
                  { value: "lab", label: "Lab" },
                ]}
              />
            )
          }
        />
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 pb-4">
          <Segmented
            label="Eligibility band"
            size="sm"
            value={band}
            onChange={setBand}
            options={[
              { value: "all", label: "Everyone", count: inSection.length },
              { value: "Not Eligible", label: "Not eligible", count: count("Not Eligible") },
              { value: "At Risk", label: "At risk", count: count("At Risk") },
              { value: "Eligible", label: "Eligible", count: count("Eligible") },
            ]}
          />
          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
            <Input
              type="search"
              aria-label="Search students"
              placeholder="Search name or roll no."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="h-8 pl-8 text-[13px]"
            />
          </div>
        </div>
        <CardBody className="px-0 pb-0">
          {loading ? (
            <div className="space-y-2 px-5 pb-5">
              {Array.from({ length: 5 }, (_, i) => (
                <Skeleton key={i} className="h-11" />
              ))}
            </div>
          ) : visible.length === 0 ? (
            <EmptyState
              className="mx-5 mb-5"
              icon={<ChartColumn />}
              title={inSection.length === 0 ? "No eligibility data yet" : "Nobody matches"}
              description={
                inSection.length === 0
                  ? "Enroll students and take attendance to see where each student stands."
                  : "Try another band or search."
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-sm">
                <thead>
                  <tr className="border-y border-border bg-surface-muted/60 text-left text-xs text-muted-foreground">
                    <th scope="col" className="px-5 py-2.5 font-medium">Student</th>
                    <th scope="col" className="px-3 py-2.5 text-right font-medium">Held</th>
                    <th scope="col" className="px-3 py-2.5 text-right font-medium">Attended</th>
                    <th scope="col" className="px-3 py-2.5 text-right font-medium">Absent</th>
                    <th scope="col" className="w-48 px-3 py-2.5 font-medium">Attendance</th>
                    <th scope="col" className="px-5 py-2.5 text-right font-medium">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {visible.map(({ student, summary, component }) => {
                    const style = eligibilityStyle(summary.eligibility);
                    return (
                      <tr key={`${student.id}-${component}`} className="hover:bg-surface-muted/50">
                        <td className="px-5 py-2.5">
                          <div className="flex items-center gap-3">
                            <Avatar name={student.name} className="size-7 text-[11px]" />
                            <div className="min-w-0">
                              <p className="truncate font-medium">{student.name}</p>
                              <p className="truncate font-mono text-xs text-muted-foreground">{student.student_roll_no ?? "—"}</p>
                            </div>
                          </div>
                        </td>
                        <td className="tabular px-3 py-2.5 text-right">{summary.total_conducted}</td>
                        <td className="tabular px-3 py-2.5 text-right">{summary.attended}</td>
                        <td className={cn("tabular px-3 py-2.5 text-right", summary.absent > 0 && "text-danger")}>{summary.absent}</td>
                        <td className="px-3 py-2.5">
                          <div className="flex items-center gap-3">
                            <ProgressBar value={summary.percentage} barClassName={style.bar} className="flex-1" />
                            <span className={cn("tabular w-12 text-right text-xs font-semibold", style.text)}>
                              {formatPercent(summary.percentage)}
                            </span>
                          </div>
                        </td>
                        <td className="px-5 py-2.5 text-right">
                          <Badge tone={style.tone} dot>
                            {summary.eligibility}
                          </Badge>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
