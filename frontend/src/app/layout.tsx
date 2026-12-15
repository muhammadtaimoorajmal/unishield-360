import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono, Noto_Nastaliq_Urdu } from "next/font/google";

import { AuthProvider } from "@/components/auth/AuthProvider";
import { AppShell } from "@/components/layout/AppShell";
import { Toaster } from "@/components/ui/toaster";
import { LOCALE_INIT_SCRIPT } from "@/i18n/script";
import { THEME_INIT_SCRIPT } from "@/lib/theme-script";

import "./globals.css";

const sans = Geist({ subsets: ["latin"], variable: "--font-geist-sans", display: "swap" });
const mono = Geist_Mono({ subsets: ["latin"], variable: "--font-geist-mono", display: "swap" });
// Urdu text in Nastaliq, the script Urdu readers expect. Not preloaded: the browser only
// downloads it when Urdu is on screen, so English users never pay for it.
const urdu = Noto_Nastaliq_Urdu({
  subsets: ["arabic"],
  weight: "variable",
  variable: "--font-urdu",
  display: "swap",
  preload: false,
});

export const metadata: Metadata = {
  title: {
    default: "UniShield 360",
    template: "%s · UniShield 360",
  },
  description:
    "Campus compliance, monitoring and attendance: gender-mixing and uniform policy monitoring with human review, and attendance with exam-eligibility tracking.",
  applicationName: "UniShield 360",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f8f9fc" },
    { media: "(prefers-color-scheme: dark)", color: "#0d1020" },
  ],
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    // The theme class and the language (lang, dir) on <html> are set before the first
    // paint by the inline scripts, so the server's English render is only a fallback.
    <html lang="en" dir="ltr" className={`${sans.variable} ${mono.variable} ${urdu.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
        <script dangerouslySetInnerHTML={{ __html: LOCALE_INIT_SCRIPT }} />
      </head>
      <body>
        <AuthProvider>
          <AppShell>{children}</AppShell>
        </AuthProvider>
        <Toaster />
      </body>
    </html>
  );
}
