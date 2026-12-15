"use client";

import { History, KeyRound, Lock, Pencil, Plus, Search, ShieldCheck, Users } from "lucide-react";
import { type FormEvent, useMemo, useState } from "react";
import { toast } from "sonner";

import { useCurrentUser } from "@/components/auth/AuthProvider";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogFormFooter } from "@/components/ui/dialog";
import { Avatar, PageHeader } from "@/components/ui/display";
import { Callout, EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/form";
import { Segmented } from "@/components/ui/segmented";
import { useI18n } from "@/i18n";
import { ADMIN, assignableRoles, canManageRole, roleLabel } from "@/lib/access";
import { type Role, apiJson, errorMessage } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import type { Gender, User } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

import { AccessLog } from "./AccessLog";

type RoleFilter = Exclude<Role, "owner" | "admin"> | "admins" | "all";
type View = "accounts" | "log";

const NO_USERS: User[] = [];

const ROLE_TONE: Record<Role, BadgeTone> = {
  owner: "primary",
  admin: "info",
  faculty: "success",
  security: "warning",
  student: "neutral",
};

function matchesRole(user: User, filter: RoleFilter): boolean {
  if (filter === "all") return true;
  return filter === "admins" ? ADMIN.includes(user.role) : user.role === filter;
}

export function UserManagement() {
  const { t, rich } = useI18n();
  const me = useCurrentUser();
  const users = useApiQuery<User[]>("/api/v1/users?limit=500");
  const [view, setView] = useState<View>("accounts");
  const [role, setRole] = useState<RoleFilter>("all");
  const [search, setSearch] = useState("");
  const [editor, setEditor] = useState<{ open: boolean; user: User | null }>({ open: false, user: null });

  const all = users.data ?? NO_USERS;
  const count = (filter: RoleFilter) => all.filter((u) => matchesRole(u, filter)).length;
  const canEdit = (u: User) => u.id === me.id || canManageRole(me.role, u.role);
  const visible = useMemo(() => {
    const term = search.trim().toLowerCase();
    return all
      .filter((u) => matchesRole(u, role))
      .filter((u) => !term || [u.name, u.email ?? "", u.student_roll_no ?? ""].some((v) => v.toLowerCase().includes(term)));
  }, [all, role, search]);

  const onSaved = (saved: User) => {
    users.mutate((current) => {
      const list = current ?? [];
      return list.some((u) => u.id === saved.id) ? list.map((u) => (u.id === saved.id ? saved : u)) : [...list, saved];
    });
    setEditor({ open: false, user: null });
  };

  return (
    <>
      <PageHeader
        title={t("users.title")}
        description={
          me.role === "owner" ? t("users.descriptionOwner") : t("users.descriptionAdmin")
        }
        actions={
          view === "accounts" && (
            <Button onClick={() => setEditor({ open: true, user: null })}>
              <Plus />
              {t("users.newUser")}
            </Button>
          )
        }
      />

      <Segmented
        label={t("users.view.label")}
        className="mb-5"
        value={view}
        onChange={setView}
        options={[
          { value: "accounts", label: t("users.view.accounts"), icon: <Users /> },
          { value: "log", label: t("users.view.log"), icon: <History /> },
        ]}
      />

      {view === "log" ? (
        <AccessLog users={all} />
      ) : (
        <>
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
            <Segmented
              label={t("users.roleFilter.label")}
              value={role}
              onChange={setRole}
              options={[
                { value: "all", label: t("users.roleFilter.everyone"), count: all.length },
                { value: "admins", label: t("users.roleFilter.admins"), count: count("admins") },
                { value: "faculty", label: t("users.roleFilter.faculty"), count: count("faculty") },
                { value: "security", label: t("users.roleFilter.security"), count: count("security") },
                { value: "student", label: t("users.roleFilter.students"), count: count("student") },
              ]}
            />
            <div className="relative w-full sm:w-72">
              <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
              <Input
                type="search"
                aria-label={t("users.search.label")}
                placeholder={t("users.search.placeholder")}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="ps-9"
              />
            </div>
          </div>

          <Card className="overflow-hidden">
            {users.error && !users.data ? (
              <ErrorState message={users.error} onRetry={users.reload} className="m-5" />
            ) : users.loading ? (
              <div className="space-y-2 p-5">
                {Array.from({ length: 8 }, (_, i) => (
                  <Skeleton key={i} className="h-11" />
                ))}
              </div>
            ) : visible.length === 0 ? (
              <EmptyState
                className="m-5"
                icon={<Users />}
                title={t("users.empty.title")}
                description={t("users.empty.description")}
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-sm">
                  <thead>
                    <tr className="border-b border-border bg-surface-muted/60 text-start text-xs text-muted-foreground">
                      <th scope="col" className="px-5 py-2.5 font-medium">{t("users.table.user")}</th>
                      <th scope="col" className="px-3 py-2.5 font-medium">{t("users.table.role")}</th>
                      <th scope="col" className="px-3 py-2.5 font-medium">{t("users.table.signIn")}</th>
                      <th scope="col" className="px-3 py-2.5 font-medium">{t("users.table.lastActive")}</th>
                      <th scope="col" className="px-5 py-2.5 text-end font-medium">
                        <span className="sr-only">{t("users.table.actions")}</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {visible.map((user) => (
                      <tr key={user.id} className="hover:bg-surface-muted/50">
                        <td className="px-5 py-2.5">
                          <div className="flex items-center gap-3">
                            <Avatar name={user.name} className="size-8" />
                            <div className="min-w-0">
                              <p className="truncate font-medium">
                                {user.name}
                                {user.id === me.id && <span className="ms-1.5 text-xs font-normal text-muted-foreground">{t("users.table.you")}</span>}
                              </p>
                              <p className="truncate text-xs text-muted-foreground">
                                {user.email ? (
                                  <bdi>{user.email}</bdi>
                                ) : user.student_roll_no ? (
                                  <bdi className="font-mono">{user.student_roll_no}</bdi>
                                ) : (
                                  t("users.table.noEmail")
                                )}
                              </p>
                            </div>
                          </div>
                        </td>
                        <td className="px-3 py-2.5">
                          <Badge tone={ROLE_TONE[user.role]}>{t(roleLabel(user.role))}</Badge>
                        </td>
                        <td className="px-3 py-2.5">
                          {!user.is_active ? (
                            <Badge tone="danger" dot>
                              {t("users.status.deactivated")}
                            </Badge>
                          ) : user.can_sign_in ? (
                            <Badge tone="success" dot>
                              {t("users.status.enabled")}
                            </Badge>
                          ) : (
                            <Badge>{t("users.status.noPassword")}</Badge>
                          )}
                        </td>
                        <td className="px-3 py-2.5 text-muted-foreground">
                          {user.last_login_at ? (
                            <time dateTime={user.last_login_at}>{timeAgo(user.last_login_at)}</time>
                          ) : (
                            t("common.state.never")
                          )}
                        </td>
                        <td className="px-5 py-2.5 text-end">
                          {canEdit(user) ? (
                            <Button variant="ghost" size="sm" onClick={() => setEditor({ open: true, user })}>
                              <Pencil />
                              {t("common.actions.edit")}
                            </Button>
                          ) : (
                            <span
                              className="inline-flex items-center gap-1.5 px-2 text-xs text-muted-foreground"
                              title={t("users.locked.hint")}
                            >
                              <Lock className="size-3.5" aria-hidden="true" />
                              <span className="sr-only">{t("users.locked.hint")}</span>
                              {t("users.locked.label")}
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}

      <Dialog
        open={editor.open}
        onClose={() => setEditor({ open: false, user: null })}
        title={editor.user ? rich("users.editor.editTitle", { name: <bdi>{editor.user.name}</bdi> }) : t("users.editor.newTitle")}
        description={
          editor.user ? t("users.editor.editDescription") : t("users.editor.newDescription")
        }
      >
        {editor.open && (
          <UserForm
            key={editor.user?.id ?? "new"}
            user={editor.user}
            isSelf={editor.user?.id === me.id}
            roles={assignableRoles(me.role)}
            onCancel={() => setEditor({ open: false, user: null })}
            onSaved={onSaved}
          />
        )}
      </Dialog>
    </>
  );
}

type FormState = {
  name: string;
  email: string;
  role: Role;
  gender: Gender | "";
  student_roll_no: string;
  department: string;
  semester: string;
  section: string;
  is_active: boolean;
  password: string;
};

function UserForm({
  user,
  isSelf,
  roles,
  onCancel,
  onSaved,
}: {
  user: User | null;
  isSelf: boolean;
  /** Roles the signed-in user may give. */
  roles: Role[];
  onCancel: () => void;
  onSaved: (user: User) => void;
}) {
  const { t } = useI18n();
  const [form, setForm] = useState<FormState>({
    name: user?.name ?? "",
    email: user?.email ?? "",
    role: user?.role ?? "student",
    gender: user?.gender ?? "",
    student_roll_no: user?.student_roll_no ?? "",
    department: user?.department ?? "",
    semester: user?.semester ?? "",
    section: user?.section ?? "",
    is_active: user?.is_active ?? true,
    password: "",
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }));

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setSaving(true);
    const blankToNull = (value: string) => (value.trim() === "" ? null : value.trim());
    const body: Record<string, unknown> = {
      name: form.name.trim(),
      email: blankToNull(form.email),
      gender: form.gender || null,
      student_roll_no: form.role === "student" ? blankToNull(form.student_roll_no) : null,
      department: blankToNull(form.department),
      semester: blankToNull(form.semester),
      section: blankToNull(form.section),
    };
    // Only send the role when it changes: the server refuses role changes on yourself.
    if (!user || form.role !== user.role) body.role = form.role;
    if (form.password) body.password = form.password;
    if (user) body.is_active = form.is_active;
    try {
      const saved = await apiJson<User>(user ? `/api/v1/users/${user.id}` : "/api/v1/users", {
        method: user ? "PATCH" : "POST",
        body: JSON.stringify(body),
      });
      toast.success(user ? t("users.toast.updated") : t("users.toast.created"), { description: saved.name });
      onSaved(saved);
    } catch (err) {
      setError(errorMessage(err));
      setSaving(false);
    }
  };

  return (
    <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4">
      {error && <Callout tone="danger">{error}</Callout>}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("users.form.fullName")} className="sm:col-span-2">
          <Input required value={form.name} onChange={(e) => set("name", e.target.value)} />
        </Field>
        <Field label={t("users.form.email")} aside={t("users.form.emailAside")}>
          <Input type="email" dir="ltr" autoComplete="off" value={form.email} onChange={(e) => set("email", e.target.value)} />
        </Field>
        <Field
          label={t("users.form.role")}
          hint={
            isSelf
              ? t("users.form.roleHint.self")
              : form.role === "owner"
                ? t("users.form.roleHint.owner")
                : form.role === "admin"
                  ? t("users.form.roleHint.admin")
                  : undefined
          }
        >
          <Select value={form.role} onChange={(e) => set("role", e.target.value as Role)} disabled={isSelf}>
            {(roles.includes(form.role) ? roles : [form.role, ...roles]).map((value) => (
              <option key={value} value={value}>
                {t(roleLabel(value))}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t("users.form.gender")}>
          <Select value={form.gender} onChange={(e) => set("gender", e.target.value as Gender | "")}>
            <option value="">{t("users.form.genderNotRecorded")}</option>
            <option value="male">{t("common.gender.male")}</option>
            <option value="female">{t("common.gender.female")}</option>
          </Select>
        </Field>
        <Field label={t("users.form.department")} aside={t("common.state.optional")}>
          <Input value={form.department} onChange={(e) => set("department", e.target.value)} />
        </Field>
        {form.role === "student" && (
          <>
            <Field label={t("users.form.rollNo")}>
              <Input className="font-mono" dir="ltr" value={form.student_roll_no} onChange={(e) => set("student_roll_no", e.target.value)} />
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label={t("users.form.semester")} aside={t("common.state.optional")}>
                <Input value={form.semester} onChange={(e) => set("semester", e.target.value)} />
              </Field>
              <Field label={t("users.form.section")} aside={t("common.state.optional")}>
                <Input value={form.section} onChange={(e) => set("section", e.target.value)} />
              </Field>
            </div>
          </>
        )}
      </div>

      <div className="rounded-lg border border-border p-4">
        <p className="flex items-center gap-2 text-sm font-medium">
          <KeyRound className="size-4 text-muted-foreground" aria-hidden="true" />
          {user ? t("users.form.resetPassword") : t("users.form.password")}
        </p>
        <p className="mt-0.5 mb-3 text-xs text-muted-foreground">
          {user ? t("users.form.passwordHintEdit") : t("users.form.passwordHintNew")}
        </p>
        <Input
          type="password"
          dir="ltr"
          autoComplete="new-password"
          aria-label={user ? t("users.form.newPassword") : t("users.form.password")}
          value={form.password}
          onChange={(e) => set("password", e.target.value)}
        />
      </div>

      {user && (
        <label className="flex items-start gap-3 rounded-lg border border-border p-4">
          <input
            type="checkbox"
            className="mt-0.5 size-4 accent-[var(--primary)]"
            checked={form.is_active}
            disabled={isSelf}
            onChange={(e) => set("is_active", e.target.checked)}
          />
          <span>
            <span className="flex items-center gap-2 text-sm font-medium">
              <ShieldCheck className="size-4 text-muted-foreground" aria-hidden="true" />
              {t("users.form.accountActive")}
            </span>
            <span className="mt-0.5 block text-xs text-muted-foreground">
              {isSelf ? t("users.form.activeHintSelf") : t("users.form.activeHint")}
            </span>
          </span>
        </label>
      )}

      <DialogFormFooter>
        <Button variant="secondary" onClick={onCancel} disabled={saving}>
          {t("common.actions.cancel")}
        </Button>
        <Button type="submit" loading={saving}>
          {user ? t("common.actions.saveChanges") : t("users.form.createUser")}
        </Button>
      </DialogFormFooter>
    </form>
  );
}
