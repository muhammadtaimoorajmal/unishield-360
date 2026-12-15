import type { Metadata } from "next";

import { LiveMonitoring } from "./LiveMonitoring";

export const metadata: Metadata = { title: "Live monitoring" };

export default function LiveMonitoringPage() {
  return <LiveMonitoring />;
}
