import { useTranslation } from 'react-i18next'
import { useIssueResetCode, usePasswordResets } from './queries'
import { Alert, Badge, Card, EmptyState, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { formatDate } from '../../lib/format'

/** People who asked for a new password, for when an emailed code cannot reach them. */
export function PasswordResets() {
  const { t, i18n } = useTranslation()
  const list = usePasswordResets()
  const issue = useIssueResetCode()
  return (
    <Card className="max-w-2xl space-y-3">
      <h2 className="text-lg font-bold">{t('admin.resets')}</h2>
      <Alert tone="warning">{t('admin.resetsHelp')}</Alert>
      {list.isPending && <Skeleton className="h-40 w-full" />}
      {list.isError && <Alert tone="danger">{apiErrorMessage(list.error, t)}</Alert>}
      {issue.isError && <Alert tone="danger">{apiErrorMessage(issue.error, t)}</Alert>}
      {list.data?.items.length === 0 && <EmptyState title={t('admin.resetsEmpty')} />}
      {!!list.data?.items.length && (
        <ul className="divide-y divide-line rounded-xl border border-line">
          {list.data.items.map(item => (
            <li key={item.user_id} className="space-y-2 px-3 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="font-semibold">
                    {item.full_name} <span className="font-mono text-xs text-ink-muted">#{item.user_id}</span>
                  </p>
                  {item.phone ? (
                    <a href={`tel:${item.phone}`} className="font-semibold text-brand underline">{item.phone}</a>
                  ) : (
                    <p className="text-sm text-ink-muted">{t('admin.resetNoPhone')}</p>
                  )}
                  <p className="break-all text-sm text-ink-muted">{item.email}</p>
                  <p className="text-xs text-ink-muted">
                    {t('admin.resetAsked', { date: formatDate(item.requested_at, i18n.resolvedLanguage ?? 'en') })}
                  </p>
                </div>
                <div className="flex flex-col items-end gap-1">
                  {item.code_expires_at && <Badge tone="brand">{t('admin.resetActive')}</Badge>}
                  <Button
                    size="sm"
                    loading={issue.isPending && issue.variables === item.user_id}
                    disabled={issue.isPending}
                    onClick={() => issue.mutate(item.user_id)}
                  >
                    {item.code_expires_at ? t('admin.resetIssueAgain') : t('admin.resetIssue')}
                  </Button>
                </div>
              </div>
              {issue.isSuccess && issue.variables === item.user_id && (
                <Alert tone="info">
                  <p>{t('admin.resetCodeFor', { name: item.full_name })}</p>
                  <p className="font-mono text-2xl font-bold tracking-widest" data-testid="reset-code">
                    {issue.data.code.slice(0, 4)} {issue.data.code.slice(4)}
                  </p>
                  <p className="text-xs">{t('admin.resetCodeHelp')}</p>
                </Alert>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
