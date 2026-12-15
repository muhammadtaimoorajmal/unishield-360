import type { Metadata } from "next";

import { AccountSettings } from "./AccountSettings";

export const metadata: Metadata = { title: "My account" };

export default function AccountPage() {
  return <AccountSettings />;
}
