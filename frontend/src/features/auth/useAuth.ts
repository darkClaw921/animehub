import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError, api, resetCsrf } from '@/shared/api/client'
import { qk } from '@/shared/api/queryKeys'
import type { AuthPolicy, User, UserSettings } from '@/shared/types/domain'

/** Текущий пользователь. 401 здесь — не ошибка, а «гость», поэтому ретраев нет. */
export function useMe() {
  return useQuery({
    queryKey: qk.auth.me,
    queryFn: async (): Promise<User | null> => {
      try {
        return await api.get<User>('/auth/me')
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null
        throw error
      }
    },
    staleTime: 60_000,
    retry: false,
  })
}

/**
 * Частичное изменение настроек: экран шлёт только то, чем управляет.
 * Сервер дописывает присланное к сохранённому, поэтому чужие ключи не страдают.
 */
export function useSaveSettings() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (settings: Partial<UserSettings>) => api.patch<User>('/auth/me', { settings }),
    onSuccess: (user) => queryClient.setQueryData(qk.auth.me, user),
  })
}

export function useAuthPolicy() {
  return useQuery({
    queryKey: qk.auth.policy,
    queryFn: () => api.get<AuthPolicy>('/auth/policy'),
    staleTime: Infinity,
  })
}

interface Credentials {
  username: string
  password: string
  remember_me?: boolean
  invite_code?: string
}

export function useLogin() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: Credentials) => api.post<User>('/auth/login', payload),
    onSuccess: (user) => {
      resetCsrf() // токен CSRF привязан к сессии, а она только что сменилась
      queryClient.setQueryData(qk.auth.me, user)
      queryClient.invalidateQueries()
    },
  })
}

export function useRegister() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: Credentials) => api.post<User>('/auth/register', payload),
    onSuccess: (user) => {
      resetCsrf()
      queryClient.setQueryData(qk.auth.me, user)
      queryClient.invalidateQueries()
    },
  })
}

export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => api.post<void>('/auth/logout'),
    onSuccess: () => {
      resetCsrf()
      queryClient.setQueryData(qk.auth.me, null)
      queryClient.clear()
    },
  })
}
