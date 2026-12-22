import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { notificationsApi } from '../../services/api/endpoints'
import { useSession } from '../auth/SessionProvider'

export const notificationKeys = {
  unread: ['notifications', 'unread'] as const,
  list: (unreadOnly: boolean, page: number) => ['notifications', 'list', unreadOnly, page] as const,
}

/** Polls gently: every 60 s, only while the tab is visible, never in the background. */
export const UNREAD_POLL_MS = 60_000

export function useUnreadCount() {
  const { status } = useSession()
  return useQuery({
    queryKey: notificationKeys.unread,
    queryFn: ({ signal }) => notificationsApi.unreadCount(signal),
    enabled: status === 'authenticated',
    refetchInterval: UNREAD_POLL_MS,
    refetchIntervalInBackground: false,
    retry: false,
  })
}

export function useNotifications(unreadOnly: boolean, page: number) {
  const { status } = useSession()
  return useQuery({
    queryKey: notificationKeys.list(unreadOnly, page),
    queryFn: ({ signal }) => notificationsApi.list({ unread_only: unreadOnly || undefined, page, page_size: 20 }, signal),
    enabled: status === 'authenticated',
  })
}

export function useNotificationActions() {
  const queryClient = useQueryClient()
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['notifications'] })
  const markRead = useMutation({ mutationFn: (id: number) => notificationsApi.markRead(id, true), onSuccess: refresh })
  const markAll = useMutation({ mutationFn: () => notificationsApi.markAllRead(), onSuccess: refresh })
  return { markRead, markAll }
}
