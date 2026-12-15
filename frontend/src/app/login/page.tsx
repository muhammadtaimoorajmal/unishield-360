import { CalendarCheck2, ScanFace, Shirt, UsersRound } from "lucide-react";
import type { Metadata } from "next";
import { Suspense } from "react";

import { Logo, LogoMark } from "@/components/brand/Logo";

import { LoginForm } from "./LoginForm";

export const metadata: Metadata = {
  title: "Sign in",
};

const PILLARS = [
  {
    icon: UsersRound,
    title: "Gender-mixing monitoring",
    text: "Flags a man and a woman staying within the configured distance, with evidence of both.",
  },
  {
    icon: Shirt,
    title: "Uniform compliance",
    text: "Checks the dress code for male students and sends exceptions for review.",
  },
  {
    icon: ScanFace,
    title: "Face-recognition attendance",
    text: "Classroom attendance with eligibility tracking against the exam threshold.",
  },
];

export default function LoginPage() {
  return (
    <main className="grid min-h-dvh bg-background lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      {/* Brand panel */}
      <section
        aria-hidden="true"
        className="relative hidden overflow-hidden bg-sidebar text-white lg:flex lg:flex-col lg:justify-between lg:p-12 xl:p-16"
      >
        <div className="pointer-events-none absolute inset-0">
          <div className="absolute -top-40 -left-32 size-[520px] rounded-full bg-[oklch(0.55_0.2_264/0.35)] blur-3xl" />
          <div className="absolute -right-40 -bottom-48 size-[560px] rounded-full bg-[oklch(0.6_0.17_220/0.22)] blur-3xl" />
          <div className="absolute inset-0 bg-[linear-gradient(oklch(1_0_0/0.04)_1px,transparent_1px),linear-gradient(90deg,oklch(1_0_0/0.04)_1px,transparent_1px)] [mask-image:radial-gradient(ellipse_at_center,black_30%,transparent_75%)] bg-[size:44px_44px]" />
        </div>

        <Logo className="relative" />

        <div className="relative max-w-lg">
          <p className="mb-4 inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3 py-1 text-xs font-medium text-white/80">
            <CalendarCheck2 className="size-3.5" />
            Smart campus platform
          </p>
          <h2 className="text-4xl leading-[1.1] font-semibold tracking-tight text-balance xl:text-5xl">
            Campus policy, safety and attendance, in one place.
          </h2>
          <ul className="mt-10 space-y-5">
            {PILLARS.map(({ icon: Icon, title, text }) => (
              <li key={title} className="flex gap-4">
                <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-white/8 ring-1 ring-white/12">
                  <Icon className="size-5 text-[oklch(0.82_0.1_250)]" />
                </span>
                <div>
                  <p className="font-medium">{title}</p>
                  <p className="mt-0.5 text-sm text-white/60">{text}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <p className="relative text-xs text-white/45">
          Every detection is a flag for human review, never an automatic penalty.
        </p>
      </section>

      {/* Sign-in form */}
      <section className="flex items-center justify-center px-6 py-12 sm:px-10">
        <div className="w-full max-w-sm animate-slide-up">
          <LogoMark className="mb-8 size-10 lg:hidden" />
          <h1 className="text-2xl font-semibold tracking-tight">Sign in</h1>
          <p className="mt-1.5 text-sm text-muted-foreground">
            Use the account your institution created for you.
          </p>
          {/* The form reads ?next=, which needs a Suspense boundary when prerendered. */}
          <Suspense fallback={null}>
            <LoginForm />
          </Suspense>
          <p className="mt-10 text-xs text-muted-foreground">
            Forgot your password? Ask your UniShield administrator to reset it.
          </p>
        </div>
      </section>
    </main>
  );
}
