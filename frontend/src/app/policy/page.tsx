import type { Metadata } from "next";

import { PolicySettings } from "./PolicySettings";

export const metadata: Metadata = { title: "Detection rules" };

export default function PolicyPage() {
  return <PolicySettings />;
}
