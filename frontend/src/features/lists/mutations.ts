/** Правки списка. Таблица перерисовывается сразу, ответ сервера только подтверждает. */

import { useMutation, useQueryClient } from '@tanstack/react-query'
import type { InfiniteData, QueryClient } from '@tanstack/react-query'

import { api } from '@/shared/api/client'
import { qk } from '@/shared/api/queryKeys'
import type { User, UserSettings } from '@/shared/types/domain'
import { watchlistKey } from '@/features/lists/queries'
import type { WatchlistParams } from '@/features/lists/queries'
import type {
  ListCounts,
  ListEntryState,
  ListRow,
  ListStatus,
  ListUpsertPayload,
  ListsPageResponse,
  MarkWatchedResponse,
} from '@/features/lists/types'

type Pages = InfiniteData<ListsPageResponse, number>

function invalidateLists(queryClient: QueryClient): void {
  queryClient.invalidateQueries({ queryKey: ['lists'] })
  queryClient.invalidateQueries({ queryKey: qk.home.feed })
}

function patchRow(row: ListRow, patch: ListUpsertPayload): ListRow {
  const next: ListRow = { ...row }
  if (patch.status) {
    next.status = patch.status
    // «Просмотрено» без явного числа означает, что пройден весь тайтл — так же считает сервер
    if (patch.status === 'completed' && row.episodes_total) {
      next.episodes_watched = row.episodes_total
      next.percent = 100
      next.percent_label = '100%'
      next.progress_label = `${row.episodes_total} / ${row.episodes_total}`
    }
  }
  if ('score' in patch) {
    next.score = patch.score ?? null
    next.score_label = patch.score == null ? '' : String(patch.score)
  }
  if (patch.notify_new_episodes !== undefined) {
    next.notify_new_episodes = patch.notify_new_episodes
  }
  return next
}

interface UpsertVars {
  animeId: number
  patch: ListUpsertPayload
  /** Прежний статус нужен для пересчёта счётчиков табов до ответа сервера. */
  fromStatus?: ListStatus
}

/**
 * PUT /me/lists/{anime_id} с оптимистичной правкой: строка сразу уезжает в другой таб,
 * счётчики пересчитываются, при ошибке всё возвращается на место.
 */
export function useUpsertListEntry(params?: WatchlistParams) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ animeId, patch }: UpsertVars) =>
      api.put<ListEntryState>(`/me/lists/${animeId}`, patch),

    onMutate: async ({ animeId, patch, fromStatus }: UpsertVars) => {
      const pageKey = params ? watchlistKey(params) : null
      await queryClient.cancelQueries({ queryKey: qk.lists.counts })
      if (pageKey) await queryClient.cancelQueries({ queryKey: pageKey })

      const prevPages = pageKey ? queryClient.getQueryData<Pages>(pageKey) : undefined
      const prevCounts = queryClient.getQueryData<ListCounts>(qk.lists.counts)

      // строка покидает таблицу, только когда таб отфильтрован по статусу
      const leaves = Boolean(patch.status && params && patch.status !== params.status)

      if (pageKey && prevPages) {
        queryClient.setQueryData<Pages>(pageKey, {
          ...prevPages,
          pages: prevPages.pages.map((page) => {
            const hit = page.items.some((item) => item.anime_id === animeId)
            const items = leaves
              ? page.items.filter((item) => item.anime_id !== animeId)
              : page.items.map((item) => (item.anime_id === animeId ? patchRow(item, patch) : item))
            return { ...page, items, total: hit && leaves ? Math.max(0, page.total - 1) : page.total }
          }),
        })
      }

      if (prevCounts && patch.status && fromStatus && patch.status !== fromStatus) {
        queryClient.setQueryData<ListCounts>(qk.lists.counts, {
          ...prevCounts,
          [fromStatus]: Math.max(0, prevCounts[fromStatus] - 1),
          [patch.status]: prevCounts[patch.status] + 1,
        })
      }

      return { pageKey, prevPages, prevCounts }
    },

    onError: (_error, _vars, context) => {
      if (!context) return
      if (context.pageKey && context.prevPages) {
        queryClient.setQueryData(context.pageKey, context.prevPages)
      }
      if (context.prevCounts) queryClient.setQueryData(qk.lists.counts, context.prevCounts)
    },

    onSettled: () => invalidateLists(queryClient),
  })
}

/** DELETE /me/lists/{anime_id} — «Убрать из списка» в меню строки. */
export function useRemoveListEntry(params?: WatchlistParams) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (animeId: number) =>
      api.delete<{ anime_id: number; counts: ListCounts }>(`/me/lists/${animeId}`),

    onMutate: async (animeId: number) => {
      const pageKey = params ? watchlistKey(params) : null
      if (pageKey) await queryClient.cancelQueries({ queryKey: pageKey })
      const prevPages = pageKey ? queryClient.getQueryData<Pages>(pageKey) : undefined

      if (pageKey && prevPages) {
        queryClient.setQueryData<Pages>(pageKey, {
          ...prevPages,
          pages: prevPages.pages.map((page) => ({
            ...page,
            items: page.items.filter((item) => item.anime_id !== animeId),
            total: page.items.some((item) => item.anime_id === animeId)
              ? Math.max(0, page.total - 1)
              : page.total,
          })),
        })
      }
      return { pageKey, prevPages }
    },

    onSuccess: (data) => queryClient.setQueryData(qk.lists.counts, data.counts),

    onError: (_error, _vars, context) => {
      if (context?.pageKey && context.prevPages) {
        queryClient.setQueryData(context.pageKey, context.prevPages)
      }
    },

    onSettled: () => invalidateLists(queryClient),
  })
}

/** «Отметить всё просмотренным» и обратная операция для отмены из тоста. */
export function useMarkNewEpisodes() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ ids, watched }: { ids?: number[]; watched: boolean }) =>
      api.post<MarkWatchedResponse>('/me/new-episodes/mark-all-watched', { ids, watched }),
    onSuccess: () => invalidateLists(queryClient),
  })
}

/** Настройки списков живут в профиле: сервер принимает объект settings целиком. */
export function useSaveListSettings() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (settings: UserSettings) => api.patch<User>('/auth/me', { settings }),
    onSuccess: (user) => {
      queryClient.setQueryData(qk.auth.me, user)
      invalidateLists(queryClient)
    },
  })
}
