import { QueryClient } from '@tanstack/react-query'

import { ApiError } from '@/shared/api/client'

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      gcTime: 5 * 60_000,
      refetchOnWindowFocus: false,
      retry: (failureCount, error) => {
        // повторяем только серверные сбои: 4xx повторять бессмысленно
        if (error instanceof ApiError) return error.status >= 500 && failureCount < 2
        return failureCount < 2
      },
    },
    mutations: {
      retry: false,
    },
  },
})
