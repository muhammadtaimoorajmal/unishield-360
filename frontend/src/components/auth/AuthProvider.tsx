"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { type Locale, getLocale, setLocale, tNow } from "@/i18n";
import { LOCALE_CHOSEN_KEY } from "@/i18n/config";

import {
  type CurrentUser,
  SESSION_EXPIRED_EVENT,
  errorMessage,
  fetchCurrentUser,
  saveMyLocale,
  signIn as apiSignIn,
  signOut as apiSignOut,
} from "@/lib/api";

type AuthState =
  | { status: "loading"; user: null; error: null }
  | { status: "authenticated"; user: CurrentUser; error: null }
  | { status: "anonymous"; user: null; error: null; /** The user signed out on purpose. */ signedOut?: boolean }
  | { status: "error"; user: null; error: string };

type AuthContextValue = AuthState & {
  signIn: (email: string, password: string) => Promise<CurrentUser>;
  signOut: () => Promise<void>;
  reload: () => Promise<void>;
  /** Replaces the signed-in user's details after the account was changed. */
  updateUser: (user: CurrentUser) => void;
  /** Switches the interface language, and saves it to the account when signed in. */
  changeLocale: (locale: Locale) => void;
};

/**
 * Set when the language was chosen before signing in: on the sign-in page, or taken
 * from the browser's preferences on a first visit (see `LOCALE_INIT_SCRIPT`). That
 * choice is the newest one, so it is saved to the account at sign-in instead of being
 * replaced by the account's language.
 */
const CHOSEN_BEFORE_SIGN_IN = LOCALE_CHOSEN_KEY;

function chosenBeforeSignIn(): boolean {
  try {
    return sessionStorage.getItem(CHOSEN_BEFORE_SIGN_IN) === "1";
  } catch {
    return false;
  }
}

function rememberChoiceBeforeSignIn(chosen: boolean): void {
  try {
    if (chosen) sessionStorage.setItem(CHOSEN_BEFORE_SIGN_IN, "1");
    else sessionStorage.removeItem(CHOSEN_BEFORE_SIGN_IN);
  } catch {
    // Private mode: the account's language wins at sign-in.
  }
}

const ANONYMOUS: AuthState = { status: "anonymous", user: null, error: null };

const AuthContext = createContext<AuthContextValue | null>(null);

/** Applies the account's language when a session starts or is restored. */
function followAccountLanguage(user: CurrentUser): void {
  if (user.locale && user.locale !== getLocale()) setLocale(user.locale);
}

async function loadSession(): Promise<AuthState> {
  try {
    const user = await fetchCurrentUser();
    if (user) followAccountLanguage(user);
    return user ? { status: "authenticated", user, error: null } : ANONYMOUS;
  } catch (error) {
    return { status: "error", user: null, error: errorMessage(error) };
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading", user: null, error: null });

  const reload = useCallback(async () => {
    setState(await loadSession());
  }, []);

  useEffect(() => {
    // Initial session check. State is only set once the request settles, and not at
    // all if the provider unmounted in the meantime.
    let active = true;
    void loadSession().then((next) => {
      if (active) setState(next);
    });
    // Any API call that finds the session gone (and cannot refresh it) ends it here;
    // the app shell then returns to the sign-in page.
    const onExpired = () => setState(ANONYMOUS);
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    return () => {
      active = false;
      window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
    };
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    let user = await apiSignIn(email, password);
    const current = getLocale();
    if (chosenBeforeSignIn() && user.locale !== current) {
      // Chosen on the sign-in page: keep it and save it to the account.
      user = await saveMyLocale(current).catch(() => ({ ...user, locale: current }));
    } else {
      followAccountLanguage(user);
    }
    rememberChoiceBeforeSignIn(false);
    setState({ status: "authenticated", user, error: null });
    return user;
  }, []);

  const updateUser = useCallback((user: CurrentUser) => {
    setState((previous) => (previous.status === "authenticated" ? { ...previous, user } : previous));
  }, []);

  const signedInId = state.status === "authenticated" ? state.user.id : null;
  const changeLocale = useCallback(
    (locale: Locale) => {
      if (locale === getLocale()) return;
      setLocale(locale);
      if (signedInId === null) {
        rememberChoiceBeforeSignIn(true);
        return;
      }
      saveMyLocale(locale)
        .then(updateUser)
        .catch(() => toast.error(tNow("language.saveFailed")));
    },
    [signedInId, updateUser],
  );

  const signOut = useCallback(async () => {
    await apiSignOut();
    setState({ status: "anonymous", user: null, error: null, signedOut: true });
  }, []);

  const value = useMemo(
    () => ({ ...state, signIn, signOut, reload, updateUser, changeLocale }),
    [state, signIn, signOut, reload, updateUser, changeLocale],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}

/** The signed-in user; only for components rendered inside the app shell. */
export function useCurrentUser(): CurrentUser {
  const auth = useAuth();
  if (auth.status !== "authenticated") throw new Error("useCurrentUser needs a signed-in user");
  return auth.user;
}
