"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import {
  type CurrentUser,
  errorMessage,
  fetchCurrentUser,
  signIn as apiSignIn,
  signOut as apiSignOut,
} from "@/lib/api";

type AuthState =
  | { status: "loading"; user: null; error: null }
  | { status: "authenticated"; user: CurrentUser; error: null }
  | { status: "anonymous"; user: null; error: null }
  | { status: "error"; user: null; error: string };

type AuthContextValue = AuthState & {
  signIn: (email: string, password: string) => Promise<CurrentUser>;
  signOut: () => Promise<void>;
  reload: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

async function loadSession(): Promise<AuthState> {
  try {
    const user = await fetchCurrentUser();
    return user
      ? { status: "authenticated", user, error: null }
      : { status: "anonymous", user: null, error: null };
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
    return () => {
      active = false;
    };
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    const user = await apiSignIn(email, password);
    setState({ status: "authenticated", user, error: null });
    return user;
  }, []);

  const signOut = useCallback(async () => {
    await apiSignOut();
    setState({ status: "anonymous", user: null, error: null });
  }, []);

  const value = useMemo(() => ({ ...state, signIn, signOut, reload }), [state, signIn, signOut, reload]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}
