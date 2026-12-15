import type { Metadata } from "next";
import { Suspense } from "react";

import { LoginForm } from "./LoginForm";
import styles from "./Login.module.css";

export const metadata: Metadata = {
  title: "Sign in · UniShield 360",
};

export default function LoginPage() {
  return (
    <main className={styles.page}>
      <section className={styles.card} aria-labelledby="login-title">
        <div className={styles.brand}>
          <svg
            width="28"
            height="28"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
          </svg>
          UniShield 360
        </div>
        <h1 id="login-title" className={styles.title}>
          Sign in
        </h1>
        <p className={styles.subtitle}>Campus compliance, monitoring and attendance.</p>
        {/* The form reads ?next=, which needs a Suspense boundary when prerendered. */}
        <Suspense fallback={null}>
          <LoginForm />
        </Suspense>
      </section>
    </main>
  );
}
