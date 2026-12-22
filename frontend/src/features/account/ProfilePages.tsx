import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Activity, Bookmark, ChevronRight, MapPin, Pencil, Settings, ShieldCheck } from 'lucide-react'
import { useSession } from '../auth/SessionProvider'
import { useMySkills, useProfile } from './queries'
import { CompletenessCard } from './CompletenessCard'
import { ProfileForm } from './ProfileForm'
import { SkillsEditor } from './SkillsEditor'
import { Alert, Badge, Card, PageHeader, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { experienceYears } from '../../lib/format'
import { jobPlace } from '../jobs/jobPlace'

function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map(part => part[0]?.toUpperCase())
    .join('')
}

function LinkRow({ to, icon: Icon, label }: { to: string; icon: typeof Bookmark; label: string }) {
  return (
    <li>
      <Link to={to} className="flex min-h-12 items-center gap-3 rounded-xl px-3 hover:bg-surface-sunken">
        <Icon aria-hidden className="size-5 text-brand" />
        <span className="flex-1 font-medium">{label}</span>
        <ChevronRight aria-hidden className="size-4 text-ink-muted" />
      </Link>
    </li>
  )
}

export function ProfilePage() {
  const { t } = useTranslation()
  const { user } = useSession()
  const profile = useProfile()
  const skills = useMySkills()
  if (!user) return null
  const p = profile.data
  const place = p ? jobPlace(p) : ''
  return (
    <div className="max-w-2xl space-y-5">
      <PageHeader title={t('nav.profile')}>
        <Link to="/profile/edit" className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-line px-4 font-semibold hover:bg-surface-sunken">
          <Pencil aria-hidden className="size-4" />
          {t('profile.edit')}
        </Link>
      </PageHeader>
      <Card className="flex items-center gap-4">
        <span aria-hidden className="flex size-16 shrink-0 items-center justify-center rounded-full bg-brand text-xl font-bold text-on-brand">
          {initials(user.full_name)}
        </span>
        <div className="min-w-0 space-y-1">
          <p className="text-xl font-bold" data-testid="profile-name">{user.full_name}</p>
          {profile.isPending ? (
            <Skeleton className="h-4 w-40" />
          ) : (
            <>
              {place && (
                <p className="flex items-center gap-1 text-sm text-ink-muted">
                  <MapPin aria-hidden className="size-4" />
                  {place}
                </p>
              )}
              <div className="flex flex-wrap gap-2">
                {p && <Badge tone={p.is_available_for_work ? 'brand' : 'neutral'}>{p.is_available_for_work ? t('profile.availableBadge') : t('profile.notAvailableBadge')}</Badge>}
                {user.is_admin && (
                  <Badge tone="warning">
                    <ShieldCheck aria-hidden className="size-3.5" />
                    {t('profile.admin')}
                  </Badge>
                )}
              </div>
            </>
          )}
          <p className="text-sm text-ink-muted">{user.email}</p>
        </div>
      </Card>
      {profile.isError && <Alert tone="danger">{apiErrorMessage(profile.error, t)}</Alert>}
      <CompletenessCard />
      {p?.bio && (
        <Card>
          <h2 className="mb-1 font-bold">{t('profile.bio')}</h2>
          <p className="whitespace-pre-line text-sm">{p.bio}</p>
        </Card>
      )}
      <Card className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold">{t('skills.mySkills')}</h2>
          <Link to="/profile/skills" className="text-sm font-semibold text-brand underline">
            {skills.data?.length ? t('skills.manage') : t('skills.add')}
          </Link>
        </div>
        {skills.data?.length ? (
          <ul className="flex flex-wrap gap-2">
            {skills.data.map(s => {
              const years = experienceYears(s.experience_years)
              return (
                <li key={s.skill_id} className="rounded-full bg-brand-soft px-3 py-1 text-sm font-semibold text-brand-strong">
                  {s.skill.name}
                  {years ? ` · ${t('skills.yearsShort', { count: years })}` : ''}
                </li>
              )
            })}
          </ul>
        ) : (
          <p className="text-sm text-ink-muted">{t('skills.none')}</p>
        )}
      </Card>
      <Card className="p-2 sm:p-2">
        <ul>
          <LinkRow to="/saved" icon={Bookmark} label={t('nav.saved')} />
          <LinkRow to="/activity" icon={Activity} label={t('nav.activity')} />
          <LinkRow to="/settings" icon={Settings} label={t('nav.settings')} />
        </ul>
      </Card>
    </div>
  )
}

export function ProfileEditPage() {
  const { t } = useTranslation()
  const { user } = useSession()
  const profile = useProfile()
  return (
    <div className="max-w-2xl space-y-5">
      <PageHeader title={t('profile.edit')}>
        <Link to="/profile" className="inline-flex min-h-11 items-center rounded-xl px-3 font-semibold text-brand underline">
          {t('profile.backToProfile')}
        </Link>
      </PageHeader>
      <CompletenessCard compact />
      {profile.isPending && <Skeleton className="h-96 w-full" />}
      {profile.isError && (
        <Alert tone="danger" action={<Button size="sm" variant="secondary" onClick={() => void profile.refetch()}>{t('auth.retry')}</Button>}>
          {apiErrorMessage(profile.error, t)}
        </Alert>
      )}
      {user && profile.data && (
        <Card>
          <ProfileForm user={user} profile={profile.data} />
        </Card>
      )}
    </div>
  )
}

export function SkillsPage() {
  const { t } = useTranslation()
  return (
    <div className="max-w-2xl space-y-5">
      <PageHeader title={t('skills.mySkills')}>
        <Link to="/profile" className="inline-flex min-h-11 items-center rounded-xl px-3 font-semibold text-brand underline">
          {t('profile.backToProfile')}
        </Link>
      </PageHeader>
      <p className="text-sm text-ink-muted">{t('skills.why')}</p>
      <Card>
        <SkillsEditor />
      </Card>
    </div>
  )
}
