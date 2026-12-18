import { createContext, useContext } from "react";
import { AuthSessionResponse, UserPublic } from "./api";

export interface AuthContextValue {
  user: UserPublic | null;
  isLoading: boolean;
  isAdminPanelUser: boolean;
  refreshSession: () => Promise<void>;
  applySession: (session: AuthSessionResponse) => void;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
