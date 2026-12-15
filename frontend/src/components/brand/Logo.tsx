import { useId } from "react";

import { cn } from "@/lib/cn";

/** The UniShield 360 mark: a shield inside a 360° orbit. */
export function LogoMark({ className }: { className?: string }) {
  const id = useId();
  return (
    <svg viewBox="0 0 32 32" className={cn("size-8", className)} aria-hidden="true">
      <defs>
        <linearGradient id={`${id}-fill`} x1="6" y1="3" x2="26" y2="29" gradientUnits="userSpaceOnUse">
          <stop stopColor="oklch(0.68 0.17 250)" />
          <stop offset="1" stopColor="oklch(0.5 0.22 272)" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill={`url(#${id}-fill)`} />
      <path
        d="M16 7.2 9.8 9.6v5.2c0 4.4 2.7 7.9 6.2 9.6 3.5-1.7 6.2-5.2 6.2-9.6V9.6L16 7.2Z"
        fill="white"
        fillOpacity="0.95"
      />
      <path
        d="m13.2 15.6 2 2 3.8-4"
        fill="none"
        stroke="oklch(0.5 0.22 272)"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M5.6 19.4a12 4.6 -12 0 0 20.8-6.8"
        fill="none"
        stroke="white"
        strokeOpacity="0.55"
        strokeWidth="1.3"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Logo({ className, collapsed = false }: { className?: string; collapsed?: boolean }) {
  return (
    <span className={cn("flex items-center gap-2.5", className)}>
      <LogoMark />
      {!collapsed && (
        <span className="leading-none">
          <span className="block text-[15px] font-semibold tracking-tight">UniShield</span>
          <span className="mt-0.5 block text-[10px] font-medium tracking-[0.2em] uppercase opacity-60">
            360 · Campus
          </span>
        </span>
      )}
    </span>
  );
}
