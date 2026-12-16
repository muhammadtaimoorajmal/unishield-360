import type { BadgeTone } from "@/components/ui/badge";
import { type MessageKeys, type Translate, tNow } from "@/i18n";
import { EVERYONE, roleLabel } from "@/lib/access";
import type { Role } from "@/lib/api";
import type { AuditAction, AuditEvent } from "@/lib/types";

/** Message key and badge tone of each audit action: render with `t(AUDIT_ACTIONS[action].label)`. */
export const AUDIT_ACTIONS: Record<AuditAction, { label: MessageKeys; tone: BadgeTone }> = {
  signed_in: { label: "users.audit.action.signed_in", tone: "neutral" },
  signed_out: { label: "users.audit.action.signed_out", tone: "neutral" },
  password_changed: { label: "users.audit.action.password_changed", tone: "info" },
  session_revoked: { label: "users.audit.action.session_revoked", tone: "info" },
  profile_updated: { label: "users.audit.action.profile_updated", tone: "info" },
  user_created: { label: "users.audit.action.user_created", tone: "success" },
  user_updated: { label: "users.audit.action.user_updated", tone: "info" },
  role_changed: { label: "users.audit.action.role_changed", tone: "warning" },
  user_deactivated: { label: "users.audit.action.user_deactivated", tone: "danger" },
  user_reactivated: { label: "users.audit.action.user_reactivated", tone: "success" },
  password_reset: { label: "users.audit.action.password_reset", tone: "warning" },
  camera_created: { label: "users.audit.action.camera_created", tone: "success" },
  camera_updated: { label: "users.audit.action.camera_updated", tone: "info" },
  camera_deleted: { label: "users.audit.action.camera_deleted", tone: "danger" },
  policy_updated: { label: "users.audit.action.policy_updated", tone: "warning" },
};

const FIELD_LABELS: Record<string, MessageKeys> = {
  name: "users.audit.field.name",
  email: "users.audit.field.email",
  role: "users.audit.field.role",
  gender: "users.audit.field.gender",
  student_roll_no: "users.audit.field.student_roll_no",
  department: "users.audit.field.department",
  semester: "users.audit.field.semester",
  section: "users.audit.field.section",
  is_active: "users.audit.field.is_active",
  can_sign_in: "users.audit.field.can_sign_in",
  camera: "users.audit.field.camera",
  location: "users.audit.field.location",
  kind: "users.audit.field.kind",
  source: "users.audit.field.source",
  enabled: "users.audit.field.enabled",
  mirror: "users.audit.field.mirror",
  hfov_deg: "users.audit.field.hfov_deg",
  mixing_enabled: "users.audit.field.mixing_enabled",
  uniform_enabled: "users.audit.field.uniform_enabled",
  mixing_distance_m: "users.audit.field.mixing_distance_m",
  distance_scale: "users.audit.field.distance_scale",
  zones: "users.audit.field.zones",
  uniform_top: "users.audit.field.uniform_top",
  uniform_bottoms: "users.audit.field.uniform_bottoms",
  uniform_threshold: "users.audit.field.uniform_threshold",
  mixing_min_seconds: "users.audit.field.mixing_min_seconds",
  clips_enabled: "users.audit.field.clips_enabled",
  merge_minutes: "users.audit.field.merge_minutes",
  retention_days: "users.audit.field.retention_days",
  dismissed_retention_days: "users.audit.field.dismissed_retention_days",
};

/**
 * Wraps data (emails, roll numbers, names) in Unicode directional isolates, the plain-text
 * equivalent of `<bdi>`, so Latin values keep their order inside an Urdu sentence.
 */
function isolate(text: string): string {
  return `⁨${text}⁩`;
}

function formatValue(field: string, value: unknown, t: Translate): string {
  if (value === null || value === undefined || value === "") return t("common.state.none");
  if (field === "role" && typeof value === "string" && EVERYONE.includes(value as Role)) {
    return t(roleLabel(value as Role));
  }
  if (field === "gender" && (value === "male" || value === "female")) return t(`common.gender.${value}`);
  if (field === "kind" && (value === "webcam" || value === "stream" || value === "file")) {
    return t(`monitoring.kind.${value}`);
  }
  if (typeof value === "boolean") return value ? t("common.state.yes") : t("common.state.no");
  if (Array.isArray(value)) return isolate(value.map(String).join(", "));
  return isolate(String(value));
}

/**
 * Short, human-readable lines describing what an audit event changed, in the interface
 * language. Pass the `t` from `useI18n()` when rendering; it defaults to the current language.
 */
export function describeDetails(event: AuditEvent, t: Translate = tNow): string[] {
  const details = event.details ?? {};
  const lines: string[] = [];
  // Camera and policy edits list their changes under "changes"; account events list
  // them at the top.
  const nested = details.changes;
  const entries = Object.entries(details).filter(([key]) => key !== "changes");
  if (nested && typeof nested === "object" && !Array.isArray(nested)) {
    entries.push(...Object.entries(nested as Record<string, unknown>));
  }
  for (const [key, value] of entries) {
    // "source": "command line" marks changes made on the server (shown last).
    if (key === "source" && value === "command line") continue;
    if (key === "sessions" && typeof value === "number") {
      lines.push(t("users.audit.devices", { count: value }));
      continue;
    }
    const labelKey = FIELD_LABELS[key];
    // Fields the interface does not know yet: show the API's name as it is.
    const field = labelKey ? t(labelKey) : isolate(key.replaceAll("_", " "));
    if (Array.isArray(value) && value.length === 2) {
      lines.push(
        t("users.audit.change", { field, from: formatValue(key, value[0], t), to: formatValue(key, value[1], t) }),
      );
    } else {
      lines.push(t("users.audit.value", { field, value: formatValue(key, value, t) }));
    }
  }
  if (details.source === "command line") lines.push(t("users.audit.fromCommandLine"));
  return lines;
}

/**
 * The browser and operating system of a user-agent string, plus a ready "Chrome on
 * Windows" style `label` in the interface language. Product names (Chrome, Windows…)
 * stay as they are; only the fallbacks are translated.
 */
export function describeUserAgent(
  userAgent: string | null,
  t: Translate = tNow,
): { browser: string; system: string; label: string } {
  let browser: string;
  let system: string;
  if (!userAgent) {
    browser = t("users.device.unknownBrowser");
    system = t("users.device.unknownSystem");
  } else {
    const ua = userAgent;
    browser = /Edg\//.test(ua)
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
                ? t("users.device.apiClient")
                : t("users.device.browser");
    system = /Windows/.test(ua)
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
                : t("users.device.otherSystem");
  }
  return { browser, system, label: t("users.device.label", { browser: isolate(browser), system: isolate(system) }) };
}
