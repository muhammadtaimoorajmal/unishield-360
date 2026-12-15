"use client";
import { useSyncExternalStore } from "react";

import { apiUrl } from "@/lib/api";

const subscribeNever = () => () => {};
const streamUrlInBrowser = () => apiUrl("/api/v1/video_feed");

export default function CamerasPage() {
  // Resolved in the browser only (null while prerendering): the API host depends on the
  // host this page was opened on.
  const streamUrl = useSyncExternalStore(subscribeNever, streamUrlInBrowser, () => null);

  return (
    <div className="animate-fade-in flex flex-col h-full">
      <div className="flex justify-between items-center mb-8">
        <h1 className="header-title mb-0">Live Surveillance</h1>
        <div className="flex items-center gap-3 bg-slate-900/50 backdrop-blur-md px-4 py-2 rounded-full border border-slate-700/50">
          <span className="relative flex h-3 w-3">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-500 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-3 w-3 bg-red-500"></span>
          </span>
          <span className="text-sm font-semibold tracking-wider text-red-400 uppercase">System Active</span>
        </div>
      </div>

      <div className="flex-1 w-full bg-black/40 backdrop-blur-sm rounded-2xl overflow-hidden border border-slate-800 shadow-[0_0_50px_rgba(0,0,0,0.5)] relative flex items-center justify-center pulse-glow">
        <div className="absolute inset-0 bg-[linear-gradient(rgba(255,255,255,0.03)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.03)_1px,transparent_1px)] bg-[size:40px_40px] pointer-events-none opacity-20"></div>
        {/* MJPEG stream: next/image cannot optimise a never-ending multipart response. */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {streamUrl && <img
          src={streamUrl}
          alt="Live Webcam Stream"
          className="w-full h-full object-contain relative z-10"
          onError={(e) => {
            (e.target as HTMLImageElement).src = '';
            (e.target as HTMLImageElement).alt = 'OFFLINE - START BACKEND';
          }}
        />}
        <div className="absolute bottom-4 left-4 z-20 bg-black/60 backdrop-blur-md px-3 py-1.5 rounded-md border border-white/10 text-xs font-mono text-white/70">
          CAM-01 / 1080P / AI-ENABLED
        </div>
      </div>
    </div>
  );
}
