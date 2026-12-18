import { QueryClient } from "@tanstack/react-query";

export function createQueryClient(retry: boolean | number = 1): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        refetchOnWindowFocus: false,
        retry,
      },
    },
  });
}
