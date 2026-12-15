import type { Metadata } from "next";

import { UserManagement } from "./UserManagement";

export const metadata: Metadata = { title: "Users & access" };

export default function UsersPage() {
  return <UserManagement />;
}
