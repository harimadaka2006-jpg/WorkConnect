import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Bell, CheckCheck } from 'lucide-react'
import type { NotificationResponse } from '../../types/contracts'
import { useNotificationActions, useNotifications } from './queries'
import { notificationTarget } from './target'
import { Alert, EmptyState, PageHeader, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { ChipTabs, Pager } from '../../components/ui/Tabs'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { cn } from '../../lib/cn'

function timeAgo(iso: string, language: string): string {
  const date = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`)
  const seconds = Math.round((date.getTime() - Date.now()) / 1000)
  const rtf = new Intl.RelativeTimeFormat(language === 'en' ? 'en-IN' : `${language}-IN`, { numeric: 'auto' })
  const abs = Math.abs(seconds)
  if (abs < 60) return rtf.format(Math.round(seconds), 'second')
  if (abs < 3600) return rtf.format(Math.round(seconds / 60), 'minute')
  if (abs < 86400) return rtf.format(Math.round(seconds / 3600), 'hour')
  return rtf.format(Math.round(seconds / 86400), 'day')
}

export function NotificationsPage() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const [filter, setFilter] = useState<'all' | 'unread'>('all')
  const [page, setPage] = useState(1)
  const list = useNotifications(filter === 'unread', page)
  const { markRead, markAll } = useNotificationActions()
  const lang = i18n.resolvedLanguage ?? 'en'

  function open(n: NotificationResponse) {
    if (!n.is_read) markRead.mutate(n.id)
    const target = notificationTarget(n)
    if (target) navigate(target)
  }

  return (
    <div className="max-w-2xl space-y-4">
      <PageHeader title={t('nav.notifications')}>
        <Button variant="secondary" size="sm" loading={markAll.isPending} onClick={() => markAll.mutate()}>
          <CheckCheck aria-hidden className="size-4" />
          {t('notifications.markAll')}
        </Button>
      </PageHeader>
      <ChipTabs
        label={t('myWork.filter')}
        value={filter}
        onChange={value => {
          setFilter(value)
          setPage(1)
        }}
        options={[
          { id: 'all', label: t('myWork.all') },
          { id: 'unread', label: t('notifications.unread') },
        ]}
      />
      {(markAll.isError || markRead.isError) && <Alert tone="danger">{apiErrorMessage(markAll.error ?? markRead.error, t)}</Alert>}
      {list.isPending && <Skeleton className="h-40 w-full" />}
      {list.isError && <Alert tone="danger">{apiErrorMessage(list.error, t)}</Alert>}
      {list.data && list.data.items.length === 0 && <EmptyState icon={<Bell aria-hidden className="size-8" />} title={t('notifications.empty')} />}
      <ul className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-surface-raised">
        {list.data?.items.map(n => (
          <li key={n.id}>
            <button
              type="button"
              onClick={() => open(n)}
              className={cn('flex w-full gap-3 px-4 py-3 text-left hover:bg-surface-sunken', !n.is_read && 'bg-brand-soft/50')}
              data-testid="notification"
            >
              <span aria-hidden className={cn('mt-2 size-2.5 shrink-0 rounded-full', n.is_read ? 'bg-transparent' : 'bg-brand')} />
              <span className="min-w-0 flex-1">
                <span className="block font-semibold">
                  {t(`notifications.types.${n.notification_type}`, { defaultValue: n.title })}
                  {!n.is_read && <span className="sr-only"> ({t('notifications.unread')})</span>}
                </span>
                <span className="block text-sm text-ink-muted">{n.message}</span>
                <span className="block text-xs text-ink-muted">{timeAgo(n.created_at, lang)}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {list.data && <Pager page={page} total={list.data.total} pageSize={20} busy={list.isFetching} onPage={setPage} />}
    </div>
  )
}
