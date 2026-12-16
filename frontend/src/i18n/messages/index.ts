import type { Locale } from "../config";
import type { MessageKey } from "../define";

import { account } from "./account";
import { attendance } from "./attendance";
import { auth } from "./auth";
import { common } from "./common";
import { dashboard } from "./dashboard";
import { labels } from "./labels";
import { language } from "./language";
import { monitoring } from "./monitoring";
import { policy } from "./policy";
import { review } from "./review";
import { shell } from "./shell";
import { students } from "./students";
import { users } from "./users";

/** Every namespace; a key is `"<namespace>.<path>"`, e.g. `"common.actions.save"`. */
const NAMESPACES = {
  account,
  attendance,
  auth,
  common,
  dashboard,
  labels,
  language,
  monitoring,
  policy,
  review,
  shell,
  students,
  users,
};

type Namespaces = typeof NAMESPACES;
export type Messages = { [N in keyof Namespaces]: Namespaces[N]["en"] };
export type MessageKeys = MessageKey<Messages>;

function catalogue(locale: Locale): Messages {
  return Object.fromEntries(
    Object.entries(NAMESPACES).map(([name, messages]) => [name, messages[locale]]),
  ) as Messages;
}

export const MESSAGES: Record<Locale, Messages> = { en: catalogue("en"), ur: catalogue("ur") };
