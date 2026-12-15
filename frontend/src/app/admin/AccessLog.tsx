"use client";

import { History, RotateCcw } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Select } from "@/components/ui/form";
import { useI18n } from "@/i18n";
import { AUDIT_ACTIONS, describeDetails } from "@/lib/audit";
import { formatDateTime, timeAgo } from "@/lib/format";
import type { AuditAction, AuditEvent, User } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

const PAGE_SIZE = 50;

/**
 * The platform's access log: sign-ins, account changes and every grant or withdrawal of
 * access, newest first. Backed by `GET /api/v1/audit`.
 */
export function AccessLog({ users }: { users: User[] }) {
  const { t } = useI18n();
  const [action, setAction] = useState<AuditAction | "">("");
  const [userId, setUserId] = useState("");
  const [limit, setLimit] = useState(PAGE_SIZE);

  const params = new URLSearchParams({ limit: String(limit) });
  if (action) params.set("action", action);
  if (userId) params.set("user_id", userId);
  const events = useApiQuery<AuditEvent[]>(`/api/v1/audit?${params.toString()}`, { refreshMs: 30_000 });
  const list = events.data ?? [];
  const filtered = action !== "" || userId !== "";

  const reset = () => {
    setAction("");
    setUserId("");
    setLimit(PAGE_SIZE);
  };

  return (
    <>
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <Select
          aria-label={t("users.log.filterAction")}
          className="w-56"
          value={action}
          onChange={(e) => {
            setAction(e.target.value as AuditAction | "");
            setLimit(PAGE_SIZE);
          }}
        >
          <option value="">{t("users.log.allActions")}</option>
          {(Object.keys(AUDIT_ACTIONS) as AuditAction[]).map((value) => (
            <option key={value} value={value}>
              {t(AUDIT_ACTIONS[value].label)}
            </option>
          ))}
        </Select>
        <Select
          aria-label={t("users.log.filterPerson")}
          className="w-64"
          value={userId}
          onChange={(e) => {
            setUserId(e.target.value);
            setLimit(PAGE_SIZE);
          }}
        >
          <option value="">{t("users.log.everyone")}</option>
          {[...users]
            .sort((a, b) => a.name.localeCompare(b.name))
            .map((user) => (
              <option key={user.id} value={user.id}>
                {user.name}
              </option>
            ))}
        </Select>
        {filtered && (
          <Button variant="ghost" size="sm" onClick={reset}>
            <RotateCcw />
            {t("common.actions.clearFilters")}
          </Button>
        )}
      </div>

      <Card className="overflow-hidden">
        {events.error && !events.data ? (
          <ErrorState message={events.error} onRetry={events.reload} className="m-5" />
        ) : events.loading ? (
          <div className="space-y-2 p-5">
            {Array.from({ length: 8 }, (_, i) => (
              <Skeleton key={i} className="h-11" />
            ))}
          </div>
        ) : list.length === 0 ? (
          <EmptyState
            className="m-5"
            icon={<History />}
            title={filtered ? t("users.log.emptyFiltered") : t("users.log.emptyNone")}
            description={t("users.log.emptyDescription")}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-sm">
              <thead>
                <tr className="border-b border-border bg-surface-muted/60 text-start text-xs text-muted-foreground">
                  <th scope="col" className="px-5 py-2.5 font-medium">{t("users.log.when")}</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">{t("users.log.action")}</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">{t("users.log.by")}</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">{t("users.log.account")}</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">{t("users.log.details")}</th>
                  <th scope="col" className="px-5 py-2.5 font-medium">{t("users.log.ipAddress")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {list.map((event) => {
                  const meta = AUDIT_ACTIONS[event.action];
                  const details = describeDetails(event, t);
                  const self = event.actor_id !== null && event.actor_id === event.target_id;
                  return (
                    <tr key={event.id} className="align-top hover:bg-surface-muted/50">
                      <td className="px-5 py-2.5 whitespace-nowrap">
                        <time dateTime={event.created_at} title={formatDateTime(event.created_at)}>
                          {timeAgo(event.created_at)}
                        </time>
                      </td>
                      <td className="px-3 py-2.5">
                        <Badge tone={meta.tone}>{t(meta.label)}</Badge>
                      </td>
                      <td className="px-3 py-2.5">
                        {event.actor_name ?? <span className="text-muted-foreground">{t("users.log.system")}</span>}
                      </td>
                      <td className="px-3 py-2.5">
                        {self ? <span className="text-muted-foreground">{t("users.log.ownAccount")}</span> : (event.target_name ?? "—")}
                      </td>
                      <td className="px-3 py-2.5 text-muted-foreground">
                        {details.length === 0 ? (
                          "—"
                        ) : (
                          <ul className="space-y-0.5">
                            {details.map((line) => (
                              <li key={line}>{line}</li>
                            ))}
                          </ul>
                        )}
                      </td>
                      <td className="px-5 py-2.5 font-mono text-xs text-muted-foreground">
                        <bdi>{event.ip_address ?? "—"}</bdi>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {list.length >= limit && (
        <div className="mt-4 flex justify-center">
          <Button variant="secondary" onClick={() => setLimit((n) => Math.min(n + PAGE_SIZE, 500))} disabled={limit >= 500}>
            {t("common.actions.showMore")}
          </Button>
        </div>
      )}
    </>
  );
}
