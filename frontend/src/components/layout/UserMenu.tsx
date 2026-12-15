"use client";

import { ChevronsUpDown, LogOut, Monitor, Moon, Sun, UserCog } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Avatar } from "@/components/ui/display";
import { MenuItem, Popover } from "@/components/ui/popover";
import { ROLE_LABELS } from "@/lib/access";
import type { CurrentUser } from "@/lib/api";
import { cn } from "@/lib/cn";
import { type ThemePreference, setThemePreference, useTheme } from "@/lib/theme";

const THEMES: { value: ThemePreference; label: string; icon: typeof Sun }[] = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "system", label: "System", icon: Monitor },
];

export function UserMenu({ user, onSignOut }: { user: CurrentUser; onSignOut: () => void }) {
  const { preference } = useTheme();

  return (
    <Popover
      className="w-72"
      trigger={(props) => (
        <button
          type="button"
          {...props}
          aria-label="Account menu"
          className="flex items-center gap-2.5 rounded-lg py-1 pr-1.5 pl-1 transition-colors hover:bg-surface-muted"
        >
          <Avatar name={user.name} />
          <span className="hidden text-left leading-tight md:block">
            <span className="block max-w-40 truncate text-[13px] font-semibold">{user.name}</span>
            <span className="block text-xs text-muted-foreground">{ROLE_LABELS[user.role]}</span>
          </span>
          <ChevronsUpDown className="hidden size-3.5 text-muted-foreground md:block" aria-hidden="true" />
        </button>
      )}
    >
      {(close) => (
        <>
          <div className="flex items-center gap-3 px-2.5 pt-2 pb-3">
            <Avatar name={user.name} className="size-10 text-sm" />
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold">{user.name}</p>
              {user.email && <p className="truncate text-xs text-muted-foreground">{user.email}</p>}
              <Badge tone="primary" className="mt-1.5">
                {ROLE_LABELS[user.role]}
              </Badge>
            </div>
          </div>

          <div className="border-t border-border px-2.5 py-2.5">
            <p className="mb-1.5 text-xs font-medium text-muted-foreground">Theme</p>
            <div className="grid grid-cols-3 gap-1 rounded-lg bg-surface-sunken p-0.5 ring-1 ring-border ring-inset" role="radiogroup" aria-label="Theme">
              {THEMES.map(({ value, label, icon: Icon }) => (
                <button
                  key={value}
                  type="button"
                  role="radio"
                  aria-checked={preference === value}
                  onClick={() => setThemePreference(value)}
                  className={cn(
                    "flex h-7 items-center justify-center gap-1.5 rounded-md text-xs font-medium transition-colors",
                    preference === value
                      ? "bg-surface text-foreground shadow-card ring-1 ring-border"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  <Icon className="size-3.5" aria-hidden="true" />
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="border-t border-border pt-1.5">
            <Link
              href="/account"
              onClick={close}
              className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors hover:bg-surface-muted"
            >
              <UserCog className="size-4 text-muted-foreground" aria-hidden="true" />
              My account
            </Link>
            <MenuItem
              onClick={() => {
                close();
                onSignOut();
              }}
              className="text-danger [&_svg]:text-danger"
            >
              <LogOut />
              Sign out
            </MenuItem>
          </div>
        </>
      )}
    </Popover>
  );
}
