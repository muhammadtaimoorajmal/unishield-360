"use client";

import { ChevronsUpDown, LogOut, Monitor, Moon, Sun, UserCog } from "lucide-react";
import Link from "next/link";

import { LanguageSwitcher } from "@/components/i18n/LanguageSwitcher";
import { Badge } from "@/components/ui/badge";
import { Avatar } from "@/components/ui/display";
import { MenuItem, Popover } from "@/components/ui/popover";
import { type MessageKeys, useI18n } from "@/i18n";
import { roleLabel } from "@/lib/access";
import type { CurrentUser } from "@/lib/api";
import { cn } from "@/lib/cn";
import { type ThemePreference, setThemePreference, useTheme } from "@/lib/theme";

const THEMES: { value: ThemePreference; label: MessageKeys; icon: typeof Sun }[] = [
  { value: "light", label: "shell.menu.light", icon: Sun },
  { value: "dark", label: "shell.menu.dark", icon: Moon },
  { value: "system", label: "shell.menu.system", icon: Monitor },
];

export function UserMenu({ user, onSignOut }: { user: CurrentUser; onSignOut: () => void }) {
  const { preference } = useTheme();
  const { t } = useI18n();

  return (
    <Popover
      className="w-72"
      trigger={(props) => (
        <button
          type="button"
          {...props}
          aria-label={t("shell.menu.account")}
          className="flex items-center gap-2.5 rounded-lg py-1 ps-1 pe-1.5 transition-colors hover:bg-surface-muted"
        >
          <Avatar name={user.name} />
          <span className="hidden text-start leading-tight md:block">
            <span className="block max-w-40 truncate text-[13px] font-semibold">{user.name}</span>
            <span className="block text-xs text-muted-foreground rtl:mt-0.5">{t(roleLabel(user.role))}</span>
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
                {t(roleLabel(user.role))}
              </Badge>
            </div>
          </div>

          <div className="border-t border-border px-2.5 py-2.5">
            <p className="mb-1.5 text-xs font-medium text-muted-foreground">{t("shell.menu.theme")}</p>
            <div className="grid grid-cols-3 gap-1 rounded-lg bg-surface-sunken p-0.5 ring-1 ring-border ring-inset" role="radiogroup" aria-label={t("shell.menu.theme")}>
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
                  {t(label)}
                </button>
              ))}
            </div>
            <p className="mt-3 mb-1.5 text-xs font-medium text-muted-foreground">{t("shell.menu.language")}</p>
            <LanguageSwitcher />
          </div>

          <div className="border-t border-border pt-1.5">
            <Link
              href="/account"
              onClick={close}
              className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors hover:bg-surface-muted"
            >
              <UserCog className="size-4 text-muted-foreground" aria-hidden="true" />
              {t("shell.nav.myAccount")}
            </Link>
            <MenuItem
              onClick={() => {
                close();
                onSignOut();
              }}
              className="text-danger [&_svg]:text-danger"
            >
              <LogOut />
              {t("shell.menu.signOut")}
            </MenuItem>
          </div>
        </>
      )}
    </Popover>
  );
}
