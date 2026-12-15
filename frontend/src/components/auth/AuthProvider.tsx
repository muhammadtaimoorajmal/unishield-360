"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import {
  type CurrentUser,
  SESSION_EXPIRED_EVENT,
  errorMessage,
  fetchCurrentUser,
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
};

const ANONYMOUS: AuthState = { status: "anonymous", user: null, error: null };

const AuthContext = createContext<AuthContextValue | null>(null);

async function loadSession(): Promise<AuthState> {
  try {
    const user = await fetchCurrentUser();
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
    const user = await apiSignIn(email, password);
    setState({ status: "authenticated", user, error: null });
    return user;
  }, []);

  const signOut = useCallback(async () => {
    await apiSignOut();
    setState({ status: "anonymous", user: null, error: null, signedOut: true });
  }, []);

  const value = useMemo(() => ({ ...state, signIn, signOut, reload }), [state, signIn, signOut, reload]);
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
