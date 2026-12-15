"use client";

import { Lock, Menu, PanelLeftClose, PanelLeftOpen, RotateCw, X } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";

import { useAuth } from "@/components/auth/AuthProvider";
import { LogoMark } from "@/components/brand/Logo";
import { Button, ButtonLink } from "@/components/ui/button";
import { Spinner } from "@/components/ui/feedback";
import { useI18n, useRevealTranslatedPage, useTranslatedTitle } from "@/i18n";
import { canAccess, isMonitoring, loginPath, roleLabel } from "@/lib/access";
import type { CurrentUser } from "@/lib/api";
import { cn } from "@/lib/cn";
import { onEventsChanged } from "@/lib/events";
import { startOfTodayIso } from "@/lib/format";
import type { Readiness, ViolationSummary } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

import { Sidebar } from "./Sidebar";
import { SystemStatus } from "./SystemStatus";
import { UserMenu } from "./UserMenu";
import { pageTitle } from "./navigation";

const PUBLIC_PATHS = new Set(["/login"]);
const SIDEBAR_KEY = "unishield-sidebar-collapsed";
const SIDEBAR_EVENT = "unishield-sidebar";

// Desktop sidebar width preference, shared through localStorage.
function subscribeSidebar(onChange: () => void) {
  window.addEventListener(SIDEBAR_EVENT, onChange);
  return () => window.removeEventListener(SIDEBAR_EVENT, onChange);
}
function readSidebarCollapsed(): boolean {
  try {
    return localStorage.getItem(SIDEBAR_KEY) === "1";
  } catch {
    return false;
  }
}
function setSidebarCollapsed(collapsed: boolean) {
  try {
    localStorage.setItem(SIDEBAR_KEY, collapsed ? "1" : "0");
  } catch {
    // Not persisted in private mode.
  }
  window.dispatchEvent(new Event(SIDEBAR_EVENT));
}

function Splash({ children }: { children?: React.ReactNode }) {
  const { t } = useI18n();
  return (
    <div className="grid min-h-dvh place-items-center bg-background px-6">
      <div className="flex flex-col items-center gap-5 text-center">
        <LogoMark className="size-11" />
        {children ?? <Spinner label={t("shell.loading")} />}
      </div>
    </div>
  );
}

/**
 * Application frame: the session gate, the sidebar and the top bar. Pages render only
 * for a signed-in user who may open them; everyone else is sent to sign in.
 */
export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const auth = useAuth();
  const { t } = useI18n();
  const isPublic = PUBLIC_PATHS.has(pathname);
  useRevealTranslatedPage();
  useTranslatedTitle(t(pathname === "/login" ? "auth.title" : pageTitle(pathname)));

  useEffect(() => {
    if (isPublic || auth.status !== "anonymous") return;
    // After an explicit sign-out start fresh; after an expired session come back here.
    router.replace(auth.signedOut ? "/login" : loginPath(window.location.pathname + window.location.search));
  }, [auth, isPublic, router]);

  if (isPublic) return <>{children}</>;

  if (auth.status === "error") {
    return (
      <Splash>
        <div className="max-w-sm">
          <p className="text-sm font-semibold">{t("shell.unreachableTitle")}</p>
          <p className="mt-1 text-sm text-muted-foreground">{auth.error}</p>
        </div>
        <Button variant="secondary" onClick={() => void auth.reload()}>
          <RotateCw />
          {t("common.actions.tryAgain")}
        </Button>
      </Splash>
    );
  }

  if (auth.status !== "authenticated") return <Splash />;

  return (
    <Workspace user={auth.user} pathname={pathname} onSignOut={auth.signOut}>
      {children}
    </Workspace>
  );
}

function Workspace({
  user,
  pathname,
  onSignOut,
  children,
}: {
  user: CurrentUser;
  pathname: string;
  onSignOut: () => Promise<void>;
  children: React.ReactNode;
}) {
  const { t } = useI18n();
  const collapsed = useSyncExternalStore(subscribeSidebar, readSidebarCollapsed, () => false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const monitoring = isMonitoring(user.role);
  const [since] = useState(startOfTodayIso);

  const health = useApiQuery<Readiness>(monitoring ? "/health/ready" : null, {
    refreshMs: 30_000,
  });
  const events = useApiQuery<ViolationSummary>(
    monitoring ? `/api/v1/violations/summary?since=${encodeURIComponent(since)}` : null,
    { refreshMs: 15_000 },
  );
  const reloadEvents = events.reload;
  useEffect(() => onEventsChanged(reloadEvents), [reloadEvents]);

  const allowed = canAccess(user.role, pathname);

  return (
    <div className="min-h-dvh bg-background">
      {/* Desktop sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 start-0 z-30 hidden border-e border-sidebar-border transition-[width] duration-200 lg:block",
          collapsed ? "w-[72px]" : "w-64",
        )}
      >
        <Sidebar
          role={user.role}
          collapsed={collapsed}
          pendingEvents={events.data?.pending}
          version={health.data?.version}
        />
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label={t("shell.nav.navigation")}>
          <button
            type="button"
            className="absolute inset-0 animate-fade-in bg-black/50"
            aria-label={t("shell.nav.closeNavigation")}
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative h-full w-72 max-w-[85vw] animate-slide-up shadow-overlay">
            <Sidebar
              role={user.role}
              collapsed={false}
              pendingEvents={events.data?.pending}
              version={health.data?.version}
              onNavigate={() => setMobileOpen(false)}
            />
            <Button
              variant="ghost"
              size="icon-sm"
              className="absolute top-4 end-3 text-sidebar-foreground hover:bg-sidebar-accent hover:text-white"
              onClick={() => setMobileOpen(false)}
              aria-label={t("shell.nav.closeNavigation")}
            >
              <X />
            </Button>
          </div>
        </div>
      )}

      <div className={cn("flex min-h-dvh flex-col transition-[padding] duration-200", collapsed ? "lg:ps-[72px]" : "lg:ps-64")}>
        <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center gap-3 border-b border-border bg-background/80 px-4 backdrop-blur-md sm:px-6">
          <Button
            variant="ghost"
            size="icon"
            className="-ms-1.5 lg:hidden"
            onClick={() => setMobileOpen(true)}
            aria-label={t("shell.nav.openNavigation")}
          >
            <Menu />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="-ms-2 hidden lg:inline-flex [&_svg]:rtl:-scale-x-100"
            onClick={() => setSidebarCollapsed(!collapsed)}
            aria-label={t(collapsed ? "shell.nav.expandSidebar" : "shell.nav.collapseSidebar")}
            title={t(collapsed ? "shell.nav.expandSidebar" : "shell.nav.collapseSidebar")}
          >
            {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
          </Button>
          <p className="truncate text-sm font-semibold">{t(pageTitle(pathname))}</p>

          <div className="ms-auto flex items-center gap-2">
            {monitoring && <SystemStatus health={health.data} error={health.error} />}
            <UserMenu user={user} onSignOut={() => void onSignOut()} />
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 animate-fade-in px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {allowed ? children : <NoAccess role={user.role} />}
        </main>
      </div>
    </div>
  );
}

function NoAccess({ role }: { role: CurrentUser["role"] }) {
  const { t } = useI18n();
  return (
    <div className="mx-auto flex max-w-md flex-col items-center py-20 text-center">
      <span className="grid size-12 place-items-center rounded-xl bg-surface-muted ring-1 ring-border">
        <Lock className="size-5 text-muted-foreground" aria-hidden="true" />
      </span>
      <h1 className="mt-5 text-lg font-semibold">{t("shell.noAccess.title")}</h1>
      <p className="mt-1.5 text-sm text-muted-foreground">
        {t("shell.noAccess.text", { role: t(roleLabel(role)) })}
      </p>
      <ButtonLink href="/" variant="secondary" className="mt-6">
        {t("common.actions.backToDashboard")}
      </ButtonLink>
    </div>
  );
}
