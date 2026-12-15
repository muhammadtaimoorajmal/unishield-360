"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { Logo } from "@/components/brand/Logo";
import { useI18n } from "@/i18n";
import type { Role } from "@/lib/api";
import { cn } from "@/lib/cn";

import { ACCOUNT_ITEM, NAV_SECTIONS, type NavItem, isActive } from "./navigation";

type SidebarProps = {
  role: Role;
  collapsed: boolean;
  pendingEvents: number | undefined;
  /** Called after a link is followed (closes the mobile drawer). */
  onNavigate?: () => void;
  version?: string;
};

function NavLink({
  item,
  collapsed,
  badge,
  onNavigate,
}: {
  item: NavItem;
  collapsed: boolean;
  badge?: number;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  const { t } = useI18n();
  const active = isActive(item.href, pathname);
  const label = t(item.label);
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      title={collapsed ? label : undefined}
      className={cn(
        "group relative flex h-9 items-center gap-3 rounded-lg px-2.5 text-[13.5px] font-medium transition-colors",
        active
          ? "bg-sidebar-accent text-white"
          : "text-sidebar-foreground/80 hover:bg-sidebar-accent/60 hover:text-white",
        collapsed && "justify-center px-0",
      )}
    >
      {active && (
        <span className="absolute top-1.5 bottom-1.5 start-0 w-0.5 rounded-full bg-primary" aria-hidden="true" />
      )}
      <Icon
        className={cn("size-[18px] shrink-0", active ? "text-white" : "text-sidebar-muted group-hover:text-white")}
        aria-hidden="true"
      />
      {!collapsed && <span className="truncate">{label}</span>}
      {badge !== undefined && badge > 0 && (
        <span
          className={cn(
            "tabular grid min-w-5 place-items-center rounded-full bg-danger px-1.5 text-[11px] leading-5 font-semibold text-white",
            collapsed ? "absolute -top-1 -end-1 min-w-4 px-1 text-[10px] leading-4" : "ms-auto",
          )}
          aria-label={t("shell.nav.awaitingReview", { count: badge })}
        >
          {badge > 99 ? "99+" : badge}
        </span>
      )}
    </Link>
  );
}

export function Sidebar({ role, collapsed, pendingEvents, onNavigate, version }: SidebarProps) {
  const { t } = useI18n();
  return (
    <div className="flex h-full flex-col bg-sidebar text-sidebar-foreground">
      <div className={cn("flex h-16 shrink-0 items-center px-4", collapsed && "justify-center px-0")}>
        <Link href="/" onClick={onNavigate} className="rounded-lg text-white" aria-label={t("shell.nav.home")}>
          <Logo collapsed={collapsed} />
        </Link>
      </div>

      <nav aria-label={t("shell.nav.main")} className="scrollbar-thin flex-1 overflow-y-auto px-3 pt-2 pb-4">
        {NAV_SECTIONS.map((section) => {
          const items = section.items.filter((item) => item.roles.includes(role));
          if (items.length === 0) return null;
          return (
            <div key={section.title ?? "main"} className="mb-5">
              {section.title &&
                (collapsed ? (
                  <div className="mx-auto mb-2 h-px w-6 bg-sidebar-border" aria-hidden="true" />
                ) : (
                  <p className="mb-1.5 px-2.5 text-[11px] font-semibold tracking-[0.08em] text-sidebar-muted uppercase">
                    {t(section.title)}
                  </p>
                ))}
              <div className="flex flex-col gap-0.5">
                {items.map((item) => (
                  <NavLink
                    key={item.href}
                    item={item}
                    collapsed={collapsed}
                    onNavigate={onNavigate}
                    badge={item.badge === "pending-events" ? pendingEvents : undefined}
                  />
                ))}
              </div>
            </div>
          );
        })}
      </nav>

      <div className="border-t border-sidebar-border px-3 py-3">
        <NavLink item={ACCOUNT_ITEM} collapsed={collapsed} onNavigate={onNavigate} />
        {!collapsed && version && (
          <p className="mt-2 px-2.5 text-[11px] text-sidebar-muted">{t("shell.nav.version", { version })}</p>
        )}
      </div>
    </div>
  );
}
