import { ReactNode, useCallback } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ApiClientError,
  AuthSessionResponse,
  fetchCurrentSession,
  logoutAccount,
  setCsrfToken,
} from "./api";
import { AuthContext } from "./useAuth";

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();

  const meQuery = useQuery({
    queryKey: ["authMe"],
    queryFn: async () => {
      try {
        return await fetchCurrentSession();
      } catch (err) {
        if (err instanceof ApiClientError && (err.statusCode === 401 || err.statusCode === 403)) {
          setCsrfToken(null);
          return null;
        }
        throw err;
      }
    },
    retry: false,
  });

  const applySession = useCallback(
    (session: AuthSessionResponse) => {
      setCsrfToken(session.csrf_token);
      queryClient.setQueryData(["authMe"], session);
    },
    [queryClient]
  );

  const refreshSession = useCallback(async () => {
    await queryClient.invalidateQueries({ queryKey: ["authMe"] });
  }, [queryClient]);

  const logout = useCallback(async () => {
    try {
      await logoutAccount();
    } finally {
      setCsrfToken(null);
      queryClient.setQueryData(["authMe"], null);
    }
  }, [queryClient]);

  const user = meQuery.data?.user ?? null;
  const isAdminPanelUser =
    user !== null &&
    (user.role === "reviewer" || user.role === "admin" || user.role === "super_admin");

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading: meQuery.isLoading,
        isAdminPanelUser,
        refreshSession,
        applySession,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
