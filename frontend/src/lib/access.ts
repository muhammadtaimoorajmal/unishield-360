import type { Role } from "@/lib/api";

export type NavItem = { href: string; label: string; roles: readonly Role[] };

const EVERYONE: readonly Role[] = ["admin", "faculty", "security", "student"];
const MONITORING: readonly Role[] = ["admin", "security"];
const STAFF: readonly Role[] = ["admin", "faculty"];

/** Sidebar entries, in order. Each page is also guarded by the same roles. */
export const NAV_ITEMS: readonly NavItem[] = [
  { href: "/", label: "Dashboard", roles: EVERYONE },
  { href: "/cameras", label: "Live Cameras", roles: MONITORING },
  { href: "/violations", label: "Violations", roles: MONITORING },
  { href: "/attendance", label: "Attendance", roles: STAFF },
];

const ROUTE_ROLES: Record<string, readonly Role[]> = {
  "/cameras": MONITORING,
  "/violations": MONITORING,
  "/attendance": STAFF,
  "/students": STAFF,
  "/admin": ["admin"],
};

export const ROLE_LABELS: Record<Role, string> = {
  admin: "Administrator",
  faculty: "Faculty",
  security: "Security Officer",
  student: "Student",
};

/** Whether `role` may open the page at `pathname`. The API enforces the same rules. */
export function canAccess(role: Role, pathname: string): boolean {
  const match = Object.keys(ROUTE_ROLES).find(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );
  return match === undefined || ROUTE_ROLES[match].includes(role);
}

/** A same-site path to return to after signing in; anything else falls back to "/". */
export function safeNextPath(next: string | null): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return "/";
  if (next === "/login" || next.startsWith("/login?")) return "/";
  return next;
}

export function initials(name: string): string {
  const parts = name.replace(/^(Dr|Prof|Mr|Ms|Mrs)\.?\s+/i, "").split(/\s+/).filter(Boolean);
  return (parts[0]?.[0] ?? "?").concat(parts.length > 1 ? parts[parts.length - 1][0] : "").toUpperCase();
}
