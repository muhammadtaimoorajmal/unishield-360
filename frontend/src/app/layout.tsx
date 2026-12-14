import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import Link from "next/link";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "UniShield 360",
  description: "Smart Campus Compliance, Monitoring, and Attendance Intelligence System",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className={inter.className}>
        <div className="app-layout">
          {/* Sidebar */}
          <aside className="sidebar">
            <div className="sidebar-header">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path>
              </svg>
              UniShield 360
            </div>
            <nav className="sidebar-nav">
              <Link href="/" className="nav-item">Dashboard</Link>
              <Link href="/cameras" className="nav-item">Live Cameras</Link>
              <Link href="/violations" className="nav-item">Violations</Link>
              <Link href="/attendance" className="nav-item">Attendance</Link>
            </nav>
          </aside>

          {/* Main Content */}
          <div className="main-content">
            <header className="topbar">
              <div className="flex items-center gap-4">
                <span className="text-sm text-gray-400 font-medium">Admin MTA</span>
                <div className="w-10 h-10 rounded-full bg-blue-600 shadow-[0_0_15px_rgba(37,99,235,0.5)] flex items-center justify-center font-bold text-white tracking-wider border border-blue-400/30">MTA</div>
              </div>
            </header>
            <main className="content-area">
              {children}
            </main>
          </div>
        </div>
      </body>
    </html>
  );
}
