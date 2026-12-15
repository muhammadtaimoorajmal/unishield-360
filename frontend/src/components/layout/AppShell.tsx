"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/components/auth/AuthProvider";
import { NAV_ITEMS, ROLE_LABELS, canAccess, initials } from "@/lib/access";
import { redirectToLogin } from "@/lib/api";

import styles from "./AppShell.module.css";

const PUBLIC_PATHS = new Set(["/login"]);

function FullScreen({ children }: { children: React.ReactNode }) {
  return <div className={styles.screenCenter}>{children}</div>;
}

/**
 * Application frame: sidebar, top bar and the session gate. Pages render only for a
 * signed-in user who is allowed to open them; everyone else is sent to sign in.
 */
export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const auth = useAuth();
  const isPublic = PUBLIC_PATHS.has(pathname);

  useEffect(() => {
    if (!isPublic && auth.status === "anonymous") redirectToLogin();
  }, [auth.status, isPublic]);

  if (isPublic) return <>{children}</>;

  if (auth.status === "error") {
    return (
      <FullScreen>
        <p>{auth.error}</p>
        <button type="button" className="btn btn-primary" onClick={() => void auth.reload()}>
          Try again
        </button>
      </FullScreen>
    );
  }

  if (auth.status !== "authenticated") {
    return (
      <FullScreen>
        <div className={styles.spinner} role="status" aria-label="Loading" />
      </FullScreen>
    );
  }

  const { user } = auth;
  const allowed = canAccess(user.role, pathname);

  const handleSignOut = async () => {
    await auth.signOut();
    router.replace("/login");
  };

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="sidebar-header">
          <svg
            width="24"
            height="24"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
          </svg>
          UniShield 360
        </div>
        <nav className="sidebar-nav" aria-label="Main">
          {NAV_ITEMS.filter((item) => item.roles.includes(user.role)).map((item) => {
            const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`nav-item ${active ? styles.navActive : ""}`}
                aria-current={active ? "page" : undefined}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
      </aside>

      <div className="main-content">
        <header className="topbar">
          <div className={styles.topbarInner}>
            <div className={styles.userMeta}>
              <span className={styles.userName}>{user.name}</span>
              <span className={styles.userRole}>{ROLE_LABELS[user.role]}</span>
            </div>
            <div className={styles.avatar} aria-hidden="true">
              {initials(user.name)}
            </div>
            <button type="button" className={styles.signOut} onClick={() => void handleSignOut()}>
              Sign out
            </button>
          </div>
        </header>
        <main className="content-area">
          {allowed ? (
            children
          ) : (
            <div className={styles.noAccess}>
              <h1>No access</h1>
              <p>Your role ({ROLE_LABELS[user.role]}) cannot open this page.</p>
              <Link href="/" className="btn btn-primary">
                Back to dashboard
              </Link>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
