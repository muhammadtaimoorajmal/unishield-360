"use client";

import { PencilLine, Plus, RotateCcw, Save, Shirt, UsersRound, X } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/display";
import { Callout, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Field, Input } from "@/components/ui/form";
import { Segmented } from "@/components/ui/segmented";
import { Toggle } from "@/components/ui/toggle";
import { useI18n } from "@/i18n";
import { apiJson, errorMessage } from "@/lib/api";
import { formatNumber, timeAgo } from "@/lib/format";
import type { SitePolicy } from "@/lib/types";
import { useApiQuery } from "@/lib/use-api";

import {
  type Draft,
  MAX_BOTTOMS,
  cleanWords,
  draftOf,
  sameDraft,
  validWords,
  wholeNumber,
  wordingBody,
} from "./draft";
import { EVIDENCE_LIMITS, EvidenceSettings } from "./EvidenceSettings";
import { UniformPreviewCard } from "./UniformPreview";
import { UnitInput } from "./UnitInput";

export function PolicySettings() {
  const { t } = useI18n();
  const query = useApiQuery<SitePolicy>("/api/v1/policy");

  return (
    <>
      <PageHeader
        title={t("policy.page.title")}
        description={t("policy.page.description")}
        eyebrow={
          query.data &&
          (query.data.updated_by_name && query.data.updated_at
            ? t("policy.page.updated", { name: query.data.updated_by_name, when: timeAgo(query.data.updated_at) })
            : t("policy.page.updatedNobody"))
        }
      />
      {query.error && !query.data ? (
        <ErrorState message={query.error} onRetry={query.reload} />
      ) : !query.data ? (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <Skeleton className="h-96" />
          <Skeleton className="h-96" />
        </div>
      ) : (
        <PolicyForm
          // A fresh form after each save, starting from what the server stored.
          key={query.data.updated_at ?? "initial"}
          policy={query.data}
          onSaved={(saved) => query.mutate(() => saved)}
        />
      )}
    </>
  );
}

function PolicyForm({ policy, onSaved }: { policy: SitePolicy; onSaved: (policy: SitePolicy) => void }) {
  const { t } = useI18n();
  const saved = draftOf(policy);
  const [draft, setDraft] = useState<Draft>(saved);
  const [newBottom, setNewBottom] = useState("");
  const [bottomError, setBottomError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((d) => ({ ...d, [key]: value }));

  const dirty = !sameDraft(draft, saved);
  const topInvalid = !validWords(draft.top);
  const seconds = Number(draft.seconds);
  const secondsInvalid = draft.seconds.trim() === "" || !Number.isFinite(seconds) || seconds < 0 || seconds > 60;
  const mergeMinutes = wholeNumber(draft.mergeMinutes, ...EVIDENCE_LIMITS.mergeMinutes);
  const retentionDays = wholeNumber(draft.retentionDays, ...EVIDENCE_LIMITS.retentionDays);
  const dismissedDays = wholeNumber(draft.dismissedDays, ...EVIDENCE_LIMITS.dismissedDays);
  const evidenceInvalid = {
    mergeMinutes: mergeMinutes === null,
    retentionDays: retentionDays === null,
    dismissedDays: dismissedDays === null,
  };
  const canSave =
    dirty &&
    !topInvalid &&
    !secondsInvalid &&
    draft.bottoms.length > 0 &&
    !Object.values(evidenceInvalid).some(Boolean);

  const addBottom = () => {
    const clean = cleanWords(newBottom);
    if (!clean) return;
    if (!validWords(clean)) return setBottomError(t("policy.uniform.invalidWords"));
    if (draft.bottoms.map(cleanWords).includes(clean)) return setBottomError(t("policy.uniform.duplicate"));
    if (draft.bottoms.length >= MAX_BOTTOMS) return setBottomError(t("policy.uniform.tooMany", { max: MAX_BOTTOMS }));
    set("bottoms", [...draft.bottoms, clean]);
    setNewBottom("");
    setBottomError(null);
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canSave) return;
    setError(null);
    setSaving(true);
    try {
      const result = await apiJson<SitePolicy>("/api/v1/policy", {
        method: "PATCH",
        body: JSON.stringify({
          uniform_enabled: draft.uniformEnabled,
          mixing_enabled: draft.mixingEnabled,
          mixing_min_seconds: seconds,
          clips_enabled: draft.clipsEnabled,
          merge_minutes: mergeMinutes,
          retention_days: retentionDays,
          dismissed_retention_days: dismissedDays,
          ...wordingBody(draft),
        }),
      });
      toast.success(t("policy.save.saved"), { description: t("policy.save.savedHint") });
      onSaved(result);
    } catch (err) {
      setError(errorMessage(err));
      toast.error(t("policy.save.failed"));
      setSaving(false);
    }
  };

  const builtIn =
    cleanWords(draft.top) === policy.default_top &&
    draft.bottoms.length === policy.default_bottoms.length &&
    draft.bottoms.every((b, i) => cleanWords(b) === policy.default_bottoms[i]);

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-6">
        {error && <Callout tone="danger">{error}</Callout>}

        <Card>
          <CardHeader title={t("policy.mixing.title")} icon={<UsersRound />} description={t("policy.mixing.description")} />
          <CardBody className="flex flex-col gap-4">
            <Toggle
              icon={<UsersRound className="size-4 text-mixing" aria-hidden="true" />}
              label={t("policy.mixing.enabled")}
              hint={t("policy.mixing.enabledHint")}
              checked={draft.mixingEnabled}
              onChange={(value) => set("mixingEnabled", value)}
            />
            <Field
              label={t("policy.mixing.seconds")}
              hint={t("policy.mixing.secondsHint")}
              error={secondsInvalid ? t("policy.mixing.secondsInvalid") : null}
            >
              <UnitInput
                unit={t("policy.mixing.unit")}
                required
                min={0}
                max={60}
                step={0.5}
                disabled={!draft.mixingEnabled}
                value={draft.seconds}
                onChange={(e) => set("seconds", e.target.value)}
              />
            </Field>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title={t("policy.uniform.title")} icon={<Shirt />} description={t("policy.uniform.description")} />
          <CardBody className="flex flex-col gap-5">
            <Toggle
              icon={<Shirt className="size-4 text-uniform" aria-hidden="true" />}
              label={t("policy.uniform.enabled")}
              hint={t("policy.uniform.enabledHint")}
              checked={draft.uniformEnabled}
              onChange={(value) => set("uniformEnabled", value)}
            />

            {!policy.rewording_available && <Callout tone="info">{t("policy.uniform.noEncoder")}</Callout>}

            <Field
              label={t("policy.uniform.top")}
              hint={t("policy.uniform.topHint")}
              error={topInvalid && draft.top.trim() !== "" ? t("policy.uniform.invalidWords") : null}
            >
              <Input
                required
                dir="ltr"
                lang="en"
                maxLength={80}
                autoComplete="off"
                spellCheck={false}
                value={draft.top}
                onChange={(e) => set("top", e.target.value)}
              />
            </Field>

            <Field
              label={t("policy.uniform.bottoms")}
              hint={t("policy.uniform.bottomsHint", { max: MAX_BOTTOMS })}
              error={bottomError}
            >
              <div className="flex flex-col gap-3">
                <ul className="flex flex-wrap gap-2">
                  {draft.bottoms.map((bottom) => (
                    <li
                      key={bottom}
                      className="inline-flex items-center gap-1 rounded-md bg-surface-muted py-1 ps-2.5 pe-1 text-sm ring-1 ring-border ring-inset"
                    >
                      <bdi lang="en">{bottom}</bdi>
                      <button
                        type="button"
                        className="grid size-5 place-items-center rounded text-muted-foreground hover:bg-surface-sunken hover:text-foreground disabled:opacity-40"
                        aria-label={t("policy.uniform.removeBottom", { name: bottom })}
                        disabled={draft.bottoms.length === 1}
                        onClick={() => set("bottoms", draft.bottoms.filter((b) => b !== bottom))}
                      >
                        <X className="size-3.5" aria-hidden="true" />
                      </button>
                    </li>
                  ))}
                </ul>
                <div className="flex items-center gap-2">
                  <Input
                    dir="ltr"
                    lang="en"
                    maxLength={80}
                    autoComplete="off"
                    spellCheck={false}
                    className="max-w-xs"
                    placeholder={t("policy.uniform.newBottom")}
                    value={newBottom}
                    disabled={draft.bottoms.length >= MAX_BOTTOMS}
                    onChange={(e) => {
                      setNewBottom(e.target.value);
                      setBottomError(null);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        addBottom();
                      }
                    }}
                  />
                  <Button
                    variant="secondary"
                    onClick={addBottom}
                    disabled={!newBottom.trim() || draft.bottoms.length >= MAX_BOTTOMS}
                  >
                    <Plus />
                    {t("policy.uniform.addBottom")}
                  </Button>
                </div>
              </div>
            </Field>

            <div className="flex flex-col gap-2">
              <p className="text-sm font-medium">{t("policy.uniform.strictness")}</p>
              <Segmented
                label={t("policy.uniform.strictness")}
                value={draft.strictness}
                onChange={(value) => set("strictness", value)}
                options={[
                  { value: "relaxed" as const, label: t("policy.uniform.level.relaxed") },
                  { value: "balanced" as const, label: t("policy.uniform.level.balanced") },
                  { value: "strict" as const, label: t("policy.uniform.level.strict") },
                  ...(saved.strictness === "custom"
                    ? [{ value: "custom" as const, label: t("policy.uniform.level.custom") }]
                    : []),
                ]}
              />
              <p className="text-xs text-muted-foreground">
                {t(`policy.uniform.strictnessHint.${draft.strictness}`, {
                  value: formatNumber(draft.threshold, { signDisplay: "always", maximumFractionDigits: 3 }),
                })}
              </p>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
              <p className="text-xs text-muted-foreground">
                {t("policy.uniform.builtIn", {
                  top: `⁨${policy.default_top}⁩`,
                  bottoms: `⁨${policy.default_bottoms.join(", ")}⁩`,
                })}
              </p>
              <Button
                variant="ghost"
                size="sm"
                disabled={builtIn}
                onClick={() => setDraft((d) => ({ ...d, top: policy.default_top, bottoms: policy.default_bottoms }))}
              >
                <RotateCcw />
                {t("policy.uniform.restore")}
              </Button>
            </div>
          </CardBody>
        </Card>

        <EvidenceSettings draft={draft} invalid={evidenceInvalid} evidence={policy.evidence} onChange={set} />

        {dirty && (
          <div
            role="status"
            className="sticky bottom-4 z-10 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-surface/95 px-4 py-3 shadow-card backdrop-blur"
          >
            <span className="flex items-center gap-2 text-sm font-medium">
              <PencilLine className="size-4 text-warning" aria-hidden="true" />
              {t("policy.save.unsaved")}
            </span>
            <div className="flex items-center gap-2">
              <Button variant="secondary" disabled={saving} onClick={() => setDraft(saved)}>
                {t("policy.save.discard")}
              </Button>
              <Button type="submit" loading={saving} disabled={!canSave}>
                <Save />
                {t("common.actions.saveChanges")}
              </Button>
            </div>
          </div>
        )}
      </form>

      <div className="xl:sticky xl:top-20 xl:self-start">
        <UniformPreviewCard draft={draft} wordingValid={!topInvalid && draft.bottoms.length > 0} />
      </div>
    </div>
  );
}
