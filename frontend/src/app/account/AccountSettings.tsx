"use client";

import { KeyRound, Monitor, Moon, Palette, Sun, UserRound } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";

import { useAuth, useCurrentUser } from "@/components/auth/AuthProvider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Avatar, DetailRow, PageHeader } from "@/components/ui/display";
import { Callout } from "@/components/ui/feedback";
import { Field, Input } from "@/components/ui/form";
import { Segmented } from "@/components/ui/segmented";
import { ROLE_LABELS } from "@/lib/access";
import { apiJson, errorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { type ThemePreference, setThemePreference, useTheme } from "@/lib/theme";

export function AccountSettings() {
  const user = useCurrentUser();
  const { preference } = useTheme();

  return (
    <>
      <PageHeader title="My account" description="Your profile, sign-in and display preferences." />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader title="Profile" icon={<UserRound />} description="Managed by your administrator." />
            <CardBody>
              <div className="mb-4 flex items-center gap-4">
                <Avatar name={user.name} className="size-14 text-lg" />
                <div className="min-w-0">
                  <p className="truncate text-base font-semibold">{user.name}</p>
                  <Badge tone="primary" className="mt-1">
                    {ROLE_LABELS[user.role]}
                  </Badge>
                </div>
              </div>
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

        <PasswordCard />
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
    <Card className="self-start">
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
