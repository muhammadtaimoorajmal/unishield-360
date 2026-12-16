import {
  CalendarCheck2,
  Cctv,
  GraduationCap,
  LayoutDashboard,
  type LucideIcon,
  ShieldExclamationPoint,
  SlidersHorizontal,
  UserCog,
  Users,
} from "lucide-react";

import type { MessageKeys } from "@/i18n";
import { ADMIN, EVERYONE, MONITORING, STAFF } from "@/lib/access";
import type { Role } from "@/lib/api";

export type NavItem = {
  href: string;
  /** Message key of the item's name. */
  label: MessageKeys;
  icon: LucideIcon;
  roles: readonly Role[];
  /** Shows the number of events awaiting review. */
  badge?: "pending-events";
};

export type NavSection = { title: MessageKeys | null; items: readonly NavItem[] };

/** Sidebar, in order. Each item only appears for the roles that may open it. */
export const NAV_SECTIONS: readonly NavSection[] = [
  {
    title: null,
    items: [{ href: "/", label: "shell.nav.dashboard", icon: LayoutDashboard, roles: EVERYONE }],
  },
  {
    title: "shell.nav.monitoring",
    items: [
      { href: "/cameras", label: "shell.nav.liveMonitoring", icon: Cctv, roles: MONITORING },
      {
        href: "/violations",
        label: "shell.nav.reviewQueue",
        icon: ShieldExclamationPoint,
        roles: MONITORING,
        badge: "pending-events",
      },
    ],
  },
  {
    title: "shell.nav.academics",
    items: [
      { href: "/attendance", label: "shell.nav.attendance", icon: CalendarCheck2, roles: STAFF },
      { href: "/students", label: "shell.nav.students", icon: GraduationCap, roles: STAFF },
    ],
  },
  {
    title: "shell.nav.administration",
    items: [
      { href: "/admin", label: "shell.nav.usersAccess", icon: Users, roles: ADMIN },
      { href: "/policy", label: "shell.nav.detectionRules", icon: SlidersHorizontal, roles: ADMIN },
    ],
  },
];

export const ACCOUNT_ITEM: NavItem = {
  href: "/account",
  label: "shell.nav.myAccount",
  icon: UserCog,
  roles: EVERYONE,
};

export function isActive(href: string, pathname: string): boolean {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

/** Message key of the title of the page at `pathname`, for the top bar. */
export function pageTitle(pathname: string): MessageKeys {
  for (const section of NAV_SECTIONS) {
    for (const item of section.items) if (isActive(item.href, pathname)) return item.label;
  }
  return isActive(ACCOUNT_ITEM.href, pathname) ? ACCOUNT_ITEM.label : "common.product";
}
