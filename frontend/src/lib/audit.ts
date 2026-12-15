import type { BadgeTone } from "@/components/ui/badge";
import { ROLE_LABELS } from "@/lib/access";
import type { Role } from "@/lib/api";
import type { AuditAction, AuditEvent } from "@/lib/types";

export const AUDIT_ACTIONS: Record<AuditAction, { label: string; tone: BadgeTone }> = {
  signed_in: { label: "Signed in", tone: "neutral" },
  signed_out: { label: "Signed out", tone: "neutral" },
  password_changed: { label: "Password changed", tone: "info" },
  session_revoked: { label: "Device signed out", tone: "info" },
  profile_updated: { label: "Profile updated", tone: "info" },
  user_created: { label: "Account created", tone: "success" },
  user_updated: { label: "Account updated", tone: "info" },
  role_changed: { label: "Role changed", tone: "warning" },
  user_deactivated: { label: "Account deactivated", tone: "danger" },
  user_reactivated: { label: "Account reactivated", tone: "success" },
  password_reset: { label: "Password reset", tone: "warning" },
};

const FIELD_LABELS: Record<string, string> = {
  name: "Name",
  email: "Email",
  role: "Role",
  gender: "Gender",
  student_roll_no: "Roll number",
  department: "Department",
  semester: "Semester",
  section: "Section",
  is_active: "Active",
  can_sign_in: "Can sign in",
};

function formatValue(field: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return "none";
  if (field === "role" && typeof value === "string" && value in ROLE_LABELS) return ROLE_LABELS[value as Role];
  if (typeof value === "boolean") return value ? "yes" : "no";
  return String(value);
}

/** Short, human-readable lines describing what an audit event changed. */
export function describeDetails(event: AuditEvent): string[] {
  const details = event.details ?? {};
  const lines: string[] = [];
  for (const [field, value] of Object.entries(details)) {
    if (field === "source") continue;
    if (field === "sessions" && typeof value === "number") {
      lines.push(value === 1 ? "1 device" : `${value} devices`);
      continue;
    }
    const label = FIELD_LABELS[field] ?? field.replaceAll("_", " ");
    if (Array.isArray(value) && value.length === 2) {
      lines.push(`${label}: ${formatValue(field, value[0])} → ${formatValue(field, value[1])}`);
    } else {
      lines.push(`${label}: ${formatValue(field, value)}`);
    }
  }
  if (details.source === "command line") lines.push("From the server command line");
  return lines;
}

/** "Chrome on Windows" style label for a browser user-agent string. */
export function describeUserAgent(userAgent: string | null): { browser: string; system: string } {
  if (!userAgent) return { browser: "Unknown browser", system: "unknown device" };
  const ua = userAgent;
  const browser = /Edg\//.test(ua)
    ? "Microsoft Edge"
    : /OPR\/|Opera/.test(ua)
      ? "Opera"
      : /Firefox\//.test(ua)
        ? "Firefox"
        : /Chrome\//.test(ua)
          ? "Chrome"
          : /Safari\//.test(ua)
            ? "Safari"
            : /python|httpx|curl|okhttp/i.test(ua)
              ? "API client"
              : "Browser";
  const system = /Windows/.test(ua)
    ? "Windows"
    : /Android/.test(ua)
      ? "Android"
      : /iPhone|iPad/.test(ua)
        ? "iOS"
        : /Mac OS X|Macintosh/.test(ua)
          ? "macOS"
          : /CrOS/.test(ua)
            ? "ChromeOS"
            : /Linux/.test(ua)
              ? "Linux"
              : "unknown system";
  return { browser, system };
}
