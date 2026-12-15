import {
  CalendarCheck2,
  Cctv,
  GraduationCap,
  LayoutDashboard,
  type LucideIcon,
  ShieldExclamationPoint,
  UserCog,
  Users,
} from "lucide-react";

import { ADMIN, EVERYONE, MONITORING, STAFF } from "@/lib/access";
import type { Role } from "@/lib/api";

export type NavItem = {
  href: string;
  label: string;
  icon: LucideIcon;
  roles: readonly Role[];
  /** Shows the number of events awaiting review. */
  badge?: "pending-events";
};

export type NavSection = { title: string | null; items: readonly NavItem[] };

/** Sidebar, in order. Each item only appears for the roles that may open it. */
export const NAV_SECTIONS: readonly NavSection[] = [
  {
    title: null,
    items: [{ href: "/", label: "Dashboard", icon: LayoutDashboard, roles: EVERYONE }],
  },
  {
    title: "Monitoring",
    items: [
      { href: "/cameras", label: "Live monitoring", icon: Cctv, roles: MONITORING },
      {
        href: "/violations",
        label: "Review queue",
        icon: ShieldExclamationPoint,
        roles: MONITORING,
        badge: "pending-events",
      },
    ],
  },
  {
    title: "Academics",
    items: [
      { href: "/attendance", label: "Attendance", icon: CalendarCheck2, roles: STAFF },
      { href: "/students", label: "Students", icon: GraduationCap, roles: STAFF },
    ],
  },
  {
    title: "Administration",
    items: [{ href: "/admin", label: "Users & access", icon: Users, roles: ADMIN }],
  },
];

export const ACCOUNT_ITEM: NavItem = {
  href: "/account",
  label: "My account",
  icon: UserCog,
  roles: EVERYONE,
};

export function isActive(href: string, pathname: string): boolean {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

/** Title of the page at `pathname`, for the top bar. */
export function pageTitle(pathname: string): string {
  for (const section of NAV_SECTIONS) {
    for (const item of section.items) if (isActive(item.href, pathname)) return item.label;
  }
  return isActive(ACCOUNT_ITEM.href, pathname) ? ACCOUNT_ITEM.label : "UniShield 360";
}
