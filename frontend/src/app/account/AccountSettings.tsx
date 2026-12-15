"use client";

import { Check, History, KeyRound, LaptopMinimal, LogOut, Monitor, Moon, Palette, Pencil, Sun, UserRound, X } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";

import { useAuth, useCurrentUser } from "@/components/auth/AuthProvider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Avatar, DetailRow, PageHeader } from "@/components/ui/display";
import { useConfirm } from "@/components/ui/dialog";
import { Callout, EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Field, Input } from "@/components/ui/form";
import { Segmented } from "@/components/ui/segmented";
import { ROLE_LABELS } from "@/lib/access";
import { AUDIT_ACTIONS, describeDetails, describeUserAgent } from "@/lib/audit";
import { apiJson, errorMessage } from "@/lib/api";
import { formatDateTime, timeAgo } from "@/lib/format";
import { type ThemePreference, setThemePreference, useTheme } from "@/lib/theme";
import type { AuditEvent, SignedInSession } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

export function AccountSettings() {
  const user = useCurrentUser();
  const { preference } = useTheme();

  return (
    <>
      <PageHeader title="My account" description="Your profile, security, signed-in devices and display preferences." />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader
              title="Profile"
              icon={<UserRound />}
              description={
                user.role === "student"
                  ? "Your record is managed by the institution. Ask the administration office to correct it."
                  : user.role === "owner"
                    ? "You can change your display name. Your role and email can be changed by another platform owner or from the server command line."
                    : user.role === "admin"
                      ? "You can change your display name. Your role and email are managed by the platform owner."
                      : "You can change your display name. Your role and email are managed by an administrator."
              }
            />
            <CardBody>
              <ProfileName />
              <dl className="divide-y divide-border border-t border-border">
                <DetailRow label="Email">{user.email ?? "—"}</DetailRow>
                {user.student_roll_no && (
                  <DetailRow label="Roll number">
                    <span className="font-mono">{user.student_roll_no}</span>
                  </DetailRow>
                )}
                <DetailRow label="Department">{user.department ?? "—"}</DetailRow>
                <DetailRow label="Last sign-in">
                  {user.last_login_at ? formatDateTime(user.last_login_at) : "This is your first session"}
                </DetailRow>
              </dl>
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Appearance" icon={<Palette />} description="Saved in this browser." />
            <CardBody>
              <Segmented
                label="Theme"
                value={preference}
                onChange={(value: ThemePreference) => setThemePreference(value)}
                options={[
                  { value: "light", label: "Light", icon: <Sun /> },
                  { value: "dark", label: "Dark", icon: <Moon /> },
                  { value: "system", label: "System", icon: <Monitor /> },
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
      toast.success("Password changed", { description: "Sign in again with your new password." });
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
        title="Change password"
        icon={<KeyRound />}
        description="You will be signed out of every device and asked to sign in again."
      />
      <CardBody>
        <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4">
          {error && <Callout tone="danger">{error}</Callout>}
          <Field label="Current password">
            <Input
              type="password"
              autoComplete="current-password"
              required
              value={form.current}
              onChange={(e) => setForm({ ...form, current: e.target.value })}
            />
          </Field>
          <Field label="New password" hint="At least 10 characters. A short phrase is easy to remember and hard to guess.">
            <Input
              type="password"
              autoComplete="new-password"
              required
              minLength={10}
              value={form.next}
              onChange={(e) => setForm({ ...form, next: e.target.value })}
            />
          </Field>
          <Field label="Repeat new password" error={mismatch ? "The passwords do not match." : null}>
            <Input
              type="password"
              autoComplete="new-password"
              required
              value={form.confirm}
              onChange={(e) => setForm({ ...form, confirm: e.target.value })}
            />
          </Field>
          <div className="flex justify-end">
            <Button type="submit" loading={saving} disabled={!form.current || !form.next || mismatch}>
              Change password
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
      toast.success("Name updated");
      setEditing(false);
    } catch (err) {
      toast.error("Could not update your name", { description: errorMessage(err) });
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
              aria-label="Display name"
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
            <Button type="submit" size="sm" loading={saving} aria-label="Save name">
              <Check />
            </Button>
            <Button
              variant="ghost"
              size="sm"
              aria-label="Cancel"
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
              <Button variant="ghost" size="sm" aria-label="Edit display name" onClick={() => setEditing(true)}>
                <Pencil />
              </Button>
            )}
          </div>
        )}
        <Badge tone="primary" className="mt-1">
          {ROLE_LABELS[user.role]}
        </Badge>
      </div>
    </div>
  );
}

function DevicesCard() {
  const sessions = useApiQuery<SignedInSession[]>("/api/v1/auth/sessions");
  const [confirm, confirmDialog] = useConfirm();
  const [busy, setBusy] = useState<string | null>(null);
  const list = sessions.data ?? [];
  const others = list.filter((s) => !s.current).length;

  const revoke = async (session: SignedInSession) => {
    const { browser, system } = describeUserAgent(session.user_agent);
    const ok = await confirm({
      title: "Sign out this device?",
      description: `${browser} on ${system} will need to sign in again.`,
      confirmLabel: "Sign out device",
      tone: "danger",
    });
    if (!ok) return;
    setBusy(session.id);
    try {
      await apiJson(`/api/v1/auth/sessions/${encodeURIComponent(session.id)}`, { method: "DELETE" });
      sessions.mutate((current) => current?.filter((s) => s.id !== session.id));
      toast.success("Device signed out");
    } catch (err) {
      toast.error("Could not sign out the device", { description: errorMessage(err) });
    } finally {
      setBusy(null);
    }
  };

  const revokeOthers = async () => {
    const ok = await confirm({
      title: "Sign out all other devices?",
      description: "Every browser except this one will need to sign in again.",
      confirmLabel: "Sign out others",
      tone: "danger",
    });
    if (!ok) return;
    setBusy("others");
    try {
      const result = await apiJson<{ revoked: number }>("/api/v1/auth/sessions/revoke-others", { method: "POST" });
      sessions.mutate((current) => current?.filter((s) => s.current));
      toast.success(result.revoked === 1 ? "1 device signed out" : `${result.revoked} devices signed out`);
    } catch (err) {
      toast.error("Could not sign out other devices", { description: errorMessage(err) });
    } finally {
      setBusy(null);
    }
  };

  return (
    <Card>
      <CardHeader
        title="Signed-in devices"
        icon={<LaptopMinimal />}
        description="Browsers where your account is signed in. Sign out any you do not recognise."
        actions={
          others > 0 && (
            <Button variant="secondary" size="sm" loading={busy === "others"} onClick={() => void revokeOthers()}>
              <LogOut />
              Sign out others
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
              const { browser, system } = describeUserAgent(session.user_agent);
              return (
                <li key={session.id} className="flex items-center gap-3 py-3 first:pt-0 last:pb-0">
                  <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-surface-muted text-muted-foreground [&_svg]:size-4.5">
                    <Monitor aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="flex items-center gap-2 text-sm font-medium">
                      {browser} on {system}
                      {session.current && (
                        <Badge tone="success" dot>
                          This device
                        </Badge>
                      )}
                    </p>
                    <p className="truncate text-xs text-muted-foreground">
                      {session.ip_address ?? "Unknown address"} · signed in {timeAgo(session.signed_in_at)} · active{" "}
                      {timeAgo(session.last_active_at)}
                    </p>
                  </div>
                  {!session.current && (
                    <Button
                      variant="ghost"
                      size="sm"
                      loading={busy === session.id}
                      aria-label={`Sign out ${browser} on ${system}`}
                      onClick={() => void revoke(session)}
                    >
                      Sign out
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

  return (
    <Card>
      <CardHeader
        title="Recent activity"
        icon={<History />}
        description="Sign-ins and changes to your account, including those made by an administrator."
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
          <EmptyState icon={<History />} title="No activity yet" description="Your sign-ins and account changes appear here." />
        ) : (
          <ol className="divide-y divide-border">
            {list.map((event) => {
              const meta = AUDIT_ACTIONS[event.action];
              const details = describeDetails(event);
              const byOther = event.actor_id !== event.target_id;
              return (
                <li key={event.id} className="flex items-start justify-between gap-3 py-2.5 first:pt-0 last:pb-0">
                  <div className="min-w-0">
                    <p className="text-sm font-medium">{meta.label}</p>
                    <p className="text-xs text-muted-foreground">
                      {byOther && <>By {event.actor_name ?? "the system"} · </>}
                      {details.length > 0 && <>{details.join(" · ")} · </>}
                      {event.ip_address ?? "Unknown address"}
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
