"use client";

import { Check, History, KeyRound, Languages, LaptopMinimal, LogOut, Monitor, Moon, Palette, Pencil, Sun, UserRound, X } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";

import { useAuth, useCurrentUser } from "@/components/auth/AuthProvider";
import { LanguageSwitcher } from "@/components/i18n/LanguageSwitcher";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Avatar, DetailRow, PageHeader } from "@/components/ui/display";
import { useConfirm } from "@/components/ui/dialog";
import { Callout, EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Field, Input } from "@/components/ui/form";
import { Segmented } from "@/components/ui/segmented";
import { type MessageKeys, useI18n } from "@/i18n";
import { roleLabel } from "@/lib/access";
import { AUDIT_ACTIONS, describeDetails, describeUserAgent } from "@/lib/audit";
import { type Role, apiJson, errorMessage } from "@/lib/api";
import { formatDateTime, timeAgo } from "@/lib/format";
import { type ThemePreference, setThemePreference, useTheme } from "@/lib/theme";
import type { AuditEvent, SignedInSession } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

const PROFILE_HINT: Record<Role, MessageKeys> = {
  student: "account.profile.hint.student",
  owner: "account.profile.hint.owner",
  admin: "account.profile.hint.admin",
  faculty: "account.profile.hint.staff",
  security: "account.profile.hint.staff",
};

export function AccountSettings() {
  const user = useCurrentUser();
  const { preference } = useTheme();
  const { t } = useI18n();

  return (
    <>
      <PageHeader title={t("account.page.title")} description={t("account.page.description")} />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader
              title={t("account.profile.title")}
              icon={<UserRound />}
              description={t(PROFILE_HINT[user.role])}
            />
            <CardBody>
              <ProfileName />
              <dl className="divide-y divide-border border-t border-border">
                <DetailRow label={t("account.profile.email")}>{user.email ? <bdi>{user.email}</bdi> : "—"}</DetailRow>
                {user.student_roll_no && (
                  <DetailRow label={t("account.profile.rollNumber")}>
                    <bdi className="font-mono">{user.student_roll_no}</bdi>
                  </DetailRow>
                )}
                <DetailRow label={t("account.profile.department")}>{user.department ?? "—"}</DetailRow>
                <DetailRow label={t("account.profile.lastSignIn")}>
                  {user.last_login_at ? formatDateTime(user.last_login_at) : t("account.profile.firstSession")}
                </DetailRow>
              </dl>
            </CardBody>
          </Card>

          <Card>
            <CardHeader
              title={t("account.language.title")}
              icon={<Languages />}
              description={t("account.language.description")}
            />
            <CardBody>
              <LanguageSwitcher />
            </CardBody>
          </Card>

          <Card>
            <CardHeader title={t("account.appearance.title")} icon={<Palette />} description={t("account.appearance.description")} />
            <CardBody>
              <Segmented
                label={t("shell.menu.theme")}
                value={preference}
                onChange={(value: ThemePreference) => setThemePreference(value)}
                options={[
                  { value: "light", label: t("shell.menu.light"), icon: <Sun /> },
                  { value: "dark", label: t("shell.menu.dark"), icon: <Moon /> },
                  { value: "system", label: t("shell.menu.system"), icon: <Monitor /> },
                ]}
              />
            </CardBody>
          </Card>
        </div>

        <div className="flex flex-col gap-6">
          <PasswordCard />
          <DevicesCard />
          <ActivityCard />
        </div>
      </div>
    </>
  );
}

function PasswordCard() {
  const auth = useAuth();
  const { t } = useI18n();
  const [form, setForm] = useState({ current: "", next: "", confirm: "" });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mismatch = form.confirm.length > 0 && form.next !== form.confirm;

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (mismatch) return;
    setError(null);
    setSaving(true);
    try {
      await apiJson("/api/v1/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: form.current, new_password: form.next }),
      });
      toast.success(t("account.password.changed"), { description: t("account.password.changedDescription") });
      // Every session, including this one, was ended by the server.
      await auth.signOut();
    } catch (err) {
      setError(errorMessage(err));
      setSaving(false);
    }
  };

  return (
    <Card>
      <CardHeader
        title={t("account.password.title")}
        icon={<KeyRound />}
        description={t("account.password.description")}
      />
      <CardBody>
        <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4">
          {error && <Callout tone="danger">{error}</Callout>}
          <Field label={t("account.password.current")}>
            <Input
              type="password"
              dir="ltr"
              autoComplete="current-password"
              required
              value={form.current}
              onChange={(e) => setForm({ ...form, current: e.target.value })}
            />
          </Field>
          <Field label={t("account.password.new")} hint={t("account.password.newHint")}>
            <Input
              type="password"
              dir="ltr"
              autoComplete="new-password"
              required
              minLength={10}
              value={form.next}
              onChange={(e) => setForm({ ...form, next: e.target.value })}
            />
          </Field>
          <Field label={t("account.password.repeat")} error={mismatch ? t("account.password.mismatch") : null}>
            <Input
              type="password"
              dir="ltr"
              autoComplete="new-password"
              required
              value={form.confirm}
              onChange={(e) => setForm({ ...form, confirm: e.target.value })}
            />
          </Field>
          <div className="flex justify-end">
            <Button type="submit" loading={saving} disabled={!form.current || !form.next || mismatch}>
              {t("account.password.submit")}
            </Button>
          </div>
        </form>
      </CardBody>
    </Card>
  );
}

function ProfileName() {
  const user = useCurrentUser();
  const auth = useAuth();
  const { t } = useI18n();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(user.name);
  const [saving, setSaving] = useState(false);
  const canEdit = user.role !== "student";

  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const next = name.trim();
    if (!next || next === user.name) {
      setEditing(false);
      setName(user.name);
      return;
    }
    setSaving(true);
    try {
      await apiJson("/api/v1/auth/me", { method: "PATCH", body: JSON.stringify({ name: next }) });
      await auth.reload();
      toast.success(t("account.name.updated"));
      setEditing(false);
    } catch (err) {
      toast.error(t("account.name.updateFailed"), { description: errorMessage(err) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mb-4 flex items-center gap-4">
      <Avatar name={user.name} className="size-14 text-lg" />
      <div className="min-w-0 flex-1">
        {editing ? (
          <form onSubmit={(event) => void save(event)} className="flex items-center gap-2">
            <Input
              aria-label={t("account.name.label")}
              autoFocus
              required
              maxLength={120}
              value={name}
              onChange={(e) => setName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Escape") {
                  setEditing(false);
                  setName(user.name);
                }
              }}
            />
            <Button type="submit" size="sm" loading={saving} aria-label={t("account.name.save")}>
              <Check />
            </Button>
            <Button
              variant="ghost"
              size="sm"
              aria-label={t("common.actions.cancel")}
              disabled={saving}
              onClick={() => {
                setEditing(false);
                setName(user.name);
              }}
            >
              <X />
            </Button>
          </form>
        ) : (
          <div className="flex items-center gap-1.5">
            <p className="truncate text-base font-semibold">{user.name}</p>
            {canEdit && (
              <Button variant="ghost" size="sm" aria-label={t("account.name.edit")} onClick={() => setEditing(true)}>
                <Pencil />
              </Button>
            )}
          </div>
        )}
        <Badge tone="primary" className="mt-1">
          {t(roleLabel(user.role))}
        </Badge>
      </div>
    </div>
  );
}

function DevicesCard() {
  const sessions = useApiQuery<SignedInSession[]>("/api/v1/auth/sessions");
  const [confirm, confirmDialog] = useConfirm();
  const { t, rich } = useI18n();
  const [busy, setBusy] = useState<string | null>(null);
  const list = sessions.data ?? [];
  const deviceName = (session: SignedInSession) => describeUserAgent(session.user_agent, t).label;
  const others = list.filter((s) => !s.current).length;

  const revoke = async (session: SignedInSession) => {
    const ok = await confirm({
      title: t("account.devices.confirmOne.title"),
      description: t("account.devices.confirmOne.description", { device: deviceName(session) }),
      confirmLabel: t("account.devices.confirmOne.confirm"),
      tone: "danger",
    });
    if (!ok) return;
    setBusy(session.id);
    try {
      await apiJson(`/api/v1/auth/sessions/${encodeURIComponent(session.id)}`, { method: "DELETE" });
      sessions.mutate((current) => current?.filter((s) => s.id !== session.id));
      toast.success(t("account.devices.signedOut"));
    } catch (err) {
      toast.error(t("account.devices.signOutFailed"), { description: errorMessage(err) });
    } finally {
      setBusy(null);
    }
  };

  const revokeOthers = async () => {
    const ok = await confirm({
      title: t("account.devices.confirmOthers.title"),
      description: t("account.devices.confirmOthers.description"),
      confirmLabel: t("account.devices.confirmOthers.confirm"),
      tone: "danger",
    });
    if (!ok) return;
    setBusy("others");
    try {
      const result = await apiJson<{ revoked: number }>("/api/v1/auth/sessions/revoke-others", { method: "POST" });
      sessions.mutate((current) => current?.filter((s) => s.current));
      toast.success(t("account.devices.othersSignedOut", { count: result.revoked }));
    } catch (err) {
      toast.error(t("account.devices.othersFailed"), { description: errorMessage(err) });
    } finally {
      setBusy(null);
    }
  };

  return (
    <Card>
      <CardHeader
        title={t("account.devices.title")}
        icon={<LaptopMinimal />}
        description={t("account.devices.description")}
        actions={
          others > 0 && (
            <Button variant="secondary" size="sm" loading={busy === "others"} onClick={() => void revokeOthers()}>
              <LogOut className="rtl:-scale-x-100" />
              {t("account.devices.signOutOthers")}
            </Button>
          )
        }
      />
      <CardBody>
        {sessions.error && !sessions.data ? (
          <ErrorState message={sessions.error} onRetry={sessions.reload} />
        ) : sessions.loading ? (
          <div className="space-y-2">
            <Skeleton className="h-14" />
            <Skeleton className="h-14" />
          </div>
        ) : (
          <ul className="divide-y divide-border">
            {list.map((session) => {
              const name = deviceName(session);
              return (
                <li key={session.id} className="flex items-center gap-3 py-3 first:pt-0 last:pb-0">
                  <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-surface-muted text-muted-foreground [&_svg]:size-4.5">
                    <Monitor aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="flex items-center gap-2 text-sm font-medium">
                      {name}
                      {session.current && (
                        <Badge tone="success" dot>
                          {t("account.devices.thisDevice")}
                        </Badge>
                      )}
                    </p>
                    <p className="truncate text-xs text-muted-foreground">
                      {rich("account.devices.meta", {
                        address: session.ip_address ? (
                          <bdi>{session.ip_address}</bdi>
                        ) : (
                          t("account.devices.unknownAddress")
                        ),
                        signedIn: timeAgo(session.signed_in_at),
                        active: timeAgo(session.last_active_at),
                      })}
                    </p>
                  </div>
                  {!session.current && (
                    <Button
                      variant="ghost"
                      size="sm"
                      loading={busy === session.id}
                      aria-label={t("account.devices.signOutDevice", { device: name })}
                      onClick={() => void revoke(session)}
                    >
                      {t("account.devices.signOut")}
                    </Button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </CardBody>
      {confirmDialog}
    </Card>
  );
}

function ActivityCard() {
  const activity = useApiQuery<AuditEvent[]>("/api/v1/auth/activity?limit=10");
  const list = activity.data ?? [];
  const { t, rich } = useI18n();

  return (
    <Card>
      <CardHeader
        title={t("account.activity.title")}
        icon={<History />}
        description={t("account.activity.description")}
      />
      <CardBody>
        {activity.error && !activity.data ? (
          <ErrorState message={activity.error} onRetry={activity.reload} />
        ) : activity.loading ? (
          <div className="space-y-2">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : list.length === 0 ? (
          <EmptyState
            icon={<History />}
            title={t("account.activity.emptyTitle")}
            description={t("account.activity.emptyText")}
          />
        ) : (
          <ol className="divide-y divide-border">
            {list.map((event) => {
              const meta = AUDIT_ACTIONS[event.action];
              const details = describeDetails(event, t);
              const byOther = event.actor_id !== event.target_id;
              return (
                <li key={event.id} className="flex items-start justify-between gap-3 py-2.5 first:pt-0 last:pb-0">
                  <div className="min-w-0">
                    <p className="text-sm font-medium">{t(meta.label)}</p>
                    <p className="text-xs text-muted-foreground">
                      {byOther && (
                        <>
                          {rich("account.activity.by", {
                            name: event.actor_name ? <bdi>{event.actor_name}</bdi> : t("account.activity.theSystem"),
                          })}
                          {" · "}
                        </>
                      )}
                      {details.length > 0 && <>{details.join(" · ")} · </>}
                      {event.ip_address ? <bdi>{event.ip_address}</bdi> : t("account.devices.unknownAddress")}
                    </p>
                  </div>
                  <time
                    dateTime={event.created_at}
                    title={formatDateTime(event.created_at)}
                    className="shrink-0 text-xs text-muted-foreground"
                  >
                    {timeAgo(event.created_at)}
                  </time>
                </li>
              );
            })}
          </ol>
        )}
      </CardBody>
    </Card>
  );
}
