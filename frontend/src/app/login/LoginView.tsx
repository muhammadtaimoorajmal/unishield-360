"use client";

import { CalendarCheck2, ScanFace, Shirt, UsersRound } from "lucide-react";
import { Suspense } from "react";

import { Logo, LogoMark } from "@/components/brand/Logo";
import { LanguageSwitcher } from "@/components/i18n/LanguageSwitcher";
import { type MessageKeys, useI18n } from "@/i18n";

import { LoginForm } from "./LoginForm";

const PILLARS: { icon: typeof UsersRound; title: MessageKeys; text: MessageKeys }[] = [
  { icon: UsersRound, title: "auth.brand.mixingTitle", text: "auth.brand.mixingText" },
  { icon: Shirt, title: "auth.brand.uniformTitle", text: "auth.brand.uniformText" },
  { icon: ScanFace, title: "auth.brand.attendanceTitle", text: "auth.brand.attendanceText" },
];

export function LoginView() {
  const { t } = useI18n();
  return (
    <main className="grid min-h-dvh bg-background lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      {/* Brand panel */}
      <section
        aria-hidden="true"
        className="relative hidden overflow-hidden bg-sidebar text-white lg:flex lg:flex-col lg:justify-between lg:p-12 xl:p-16"
      >
        <div className="pointer-events-none absolute inset-0">
          <div className="absolute -start-32 -top-40 size-[520px] rounded-full bg-[oklch(0.55_0.2_264/0.35)] blur-3xl" />
          <div className="absolute -end-40 -bottom-48 size-[560px] rounded-full bg-[oklch(0.6_0.17_220/0.22)] blur-3xl" />
          <div className="absolute inset-0 bg-[linear-gradient(oklch(1_0_0/0.04)_1px,transparent_1px),linear-gradient(90deg,oklch(1_0_0/0.04)_1px,transparent_1px)] [mask-image:radial-gradient(ellipse_at_center,black_30%,transparent_75%)] bg-[size:44px_44px]" />
        </div>

        <Logo className="relative" />

        <div className="relative max-w-lg">
          <p className="mb-4 inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3 py-1 text-xs font-medium text-white/80">
            <CalendarCheck2 className="size-3.5" />
            {t("auth.brand.tag")}
          </p>
          <h2 className="text-4xl leading-[1.1] font-semibold tracking-tight text-balance xl:text-5xl rtl:leading-[1.7]">
            {t("auth.brand.headline")}
          </h2>
          <ul className="mt-10 space-y-5">
            {PILLARS.map(({ icon: Icon, title, text }) => (
              <li key={title} className="flex gap-4">
                <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-white/8 ring-1 ring-white/12">
                  <Icon className="size-5 text-[oklch(0.82_0.1_250)]" />
                </span>
                <div>
                  <p className="font-medium">{t(title)}</p>
                  <p className="mt-0.5 text-sm text-white/60">{t(text)}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <p className="relative text-xs text-white/45">{t("auth.brand.footnote")}</p>
      </section>

      {/* Sign-in form */}
      <section className="relative flex items-center justify-center px-6 py-12 sm:px-10">
        <LanguageSwitcher variant="compact" className="absolute end-6 top-6 sm:end-10" />
        <div className="w-full max-w-sm animate-slide-up">
          <LogoMark className="mb-8 size-10 lg:hidden" />
          <h1 className="text-2xl font-semibold tracking-tight">{t("auth.title")}</h1>
          <p className="mt-1.5 text-sm text-muted-foreground">{t("auth.subtitle")}</p>
          {/* The form reads ?next=, which needs a Suspense boundary when prerendered. */}
          <Suspense fallback={null}>
            <LoginForm />
          </Suspense>
          <p className="mt-10 text-xs text-muted-foreground">{t("auth.forgot")}</p>
        </div>
      </section>
    </main>
  );
}
