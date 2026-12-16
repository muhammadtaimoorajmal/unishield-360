import type { MessageKeys } from "@/i18n";
import type { Role } from "@/lib/api";

export const EVERYONE: readonly Role[] = ["owner", "admin", "faculty", "security", "student"];
/** Administrator-level access. Owners can do everything administrators can. */
export const ADMIN: readonly Role[] = ["owner", "admin"];
export const MONITORING: readonly Role[] = [...ADMIN, "security"];
export const STAFF: readonly Role[] = [...ADMIN, "faculty"];

/**
 * Roles allowed on each page (by path prefix). The API enforces the same rules; this
 * only decides what the interface offers. Pages not listed are open to every role.
 */
export const ROUTE_ROLES: Record<string, readonly Role[]> = {
  "/cameras": MONITORING,
  "/violations": MONITORING,
  "/attendance": STAFF,
  "/students": STAFF,
  "/admin": ADMIN,
  "/policy": ADMIN,
};

/** Message key of a role's name, e.g. `t(roleLabel("admin"))`. */
export function roleLabel(role: Role): MessageKeys {
  return `common.roles.${role}`;
}

function routePrefix(pathname: string): string | undefined {
  return Object.keys(ROUTE_ROLES).find(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );
}

/** Whether `role` may open the page at `pathname`. */
export function canAccess(role: Role, pathname: string): boolean {
  const prefix = routePrefix(pathname);
  return prefix === undefined || ROUTE_ROLES[prefix].includes(role);
}

export function isMonitoring(role: Role): boolean {
  return MONITORING.includes(role);
}

export function isStaff(role: Role): boolean {
  return STAFF.includes(role);
}

export function isAdmin(role: Role): boolean {
  return ADMIN.includes(role);
}

/**
 * Whether `actor` may edit an account with `target` role. Mirrors the API: owners manage
 * everyone; administrators manage faculty, security officers and students.
 */
export function canManageRole(actor: Role, target: Role): boolean {
  if (actor === "owner") return true;
  return actor === "admin" && !ADMIN.includes(target);
}

/** Roles `actor` may give to an account, most privileged last. */
export function assignableRoles(actor: Role): Role[] {
  return (["student", "faculty", "security", "admin", "owner"] as Role[]).filter((role) =>
    canManageRole(actor, role),
  );
}

/** A same-site path to return to after signing in; anything else falls back to "/". */
export function safeNextPath(next: string | null): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return "/";
  if (next === "/login" || next.startsWith("/login?")) return "/";
  return next;
}

/** The sign-in page, returning to `next` afterwards. */
export function loginPath(next: string): string {
  const target = safeNextPath(next);
  return target === "/" ? "/login" : `/login?next=${encodeURIComponent(target)}`;
}

export function initials(name: string): string {
  const parts = name.replace(/^(Dr|Prof|Mr|Ms|Mrs)\.?\s+/i, "").split(/\s+/).filter(Boolean);
  return (parts[0]?.[0] ?? "?").concat(parts.length > 1 ? parts[parts.length - 1][0] : "").toUpperCase();
}
