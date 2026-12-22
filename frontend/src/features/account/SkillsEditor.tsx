import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Plus, Search, Trash2 } from 'lucide-react'
import { useMySkills, useSkillCatalogue, useSkillMutations } from './queries'
import { useCategories } from '../jobs/queries'
import { categoryLabel } from '../jobs/categoryLabel'
import { Alert, Badge, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { TextField } from '../../components/ui/Field'
import { ChipTabs } from '../../components/ui/Tabs'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { experienceYears } from '../../lib/format'

function YearsInput({ value, onCommit, label, disabled }: { value: number; onCommit: (years: number) => void; label: string; disabled?: boolean }) {
  const [draft, setDraft] = useState(String(value))
  const commit = () => {
    const n = Number(draft)
    if (Number.isFinite(n) && n >= 0 && n <= 80 && n !== value) onCommit(Math.round(n * 10) / 10)
    else setDraft(String(value))
  }
  return (
    <input
      type="number"
      inputMode="decimal"
      min={0}
      max={80}
      step="0.5"
      aria-label={label}
      value={draft}
      disabled={disabled}
      onChange={e => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={e => e.key === 'Enter' && commit()}
      className="min-h-10 w-20 rounded-lg border border-line bg-surface-raised px-2 text-center"
    />
  )
}

/**
 * The user's skills from the official catalogue, with years of experience.
 * Skills feed the AI recommendations.
 */
export function SkillsEditor() {
  const { t } = useTranslation()
  const mine = useMySkills()
  const categories = useCategories()
  const { add, update, remove } = useSkillMutations()
  const [category, setCategory] = useState('')
  const [search, setSearch] = useState('')
  const catalogue = useSkillCatalogue(search, category)
  const ownedIds = new Set(mine.data?.map(s => s.skill_id))
  const error = add.error ?? update.error ?? remove.error

  return (
    <div className="space-y-5">
      <section className="space-y-3" aria-labelledby="my-skills-title">
        <h2 id="my-skills-title" className="text-lg font-bold">
          {t('skills.yourSkills', { count: mine.data?.length ?? 0 })}
        </h2>
        {mine.isPending && <Skeleton className="h-16 w-full" />}
        {mine.isError && <Alert tone="danger">{apiErrorMessage(mine.error, t)}</Alert>}
        {mine.data && mine.data.length === 0 && <p className="text-sm text-ink-muted">{t('skills.none')}</p>}
        <ul className="space-y-2">
          {mine.data?.map(item => (
            <li key={item.skill_id} className="flex flex-wrap items-center gap-3 rounded-xl border border-line p-3" data-testid="my-skill">
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{item.skill.name}</p>
                <p className="text-xs text-ink-muted">{categoryLabel(t, item.skill.category)}</p>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <YearsInput
                  value={experienceYears(item.experience_years) ?? 0}
                  label={t('skills.yearsFor', { name: item.skill.name })}
                  disabled={update.isPending}
                  onCommit={years => update.mutate({ skillId: item.skill_id, years })}
                />
                <span aria-hidden>{t('skills.years')}</span>
              </label>
              <Button
                size="sm"
                variant="ghost"
                aria-label={t('skills.removeNamed', { name: item.skill.name })}
                disabled={remove.isPending}
                onClick={() => remove.mutate(item.skill_id)}
              >
                <Trash2 aria-hidden className="size-4" />
              </Button>
            </li>
          ))}
        </ul>
      </section>

      <section className="space-y-3" aria-labelledby="add-skills-title">
        <h2 id="add-skills-title" className="text-lg font-bold">
          {t('skills.addTitle')}
        </h2>
        <ChipTabs
          label={t('search.category')}
          value={category}
          onChange={setCategory}
          options={[{ id: '', label: t('search.allCategories') }, ...(categories.data ?? []).map(name => ({ id: name, label: categoryLabel(t, name) }))]}
        />
        <TextField
          label={t('skills.searchLabel')}
          value={search}
          maxLength={150}
          placeholder={t('skills.searchPlaceholder')}
          onChange={e => setSearch(e.target.value)}
          trailing={<Search aria-hidden className="mr-2 size-5 text-ink-muted" />}
        />
        {!search.trim() && !category && <p className="text-sm text-ink-muted">{t('skills.pickHint')}</p>}
        {catalogue.isFetching && !catalogue.data && <Skeleton className="h-12 w-full" />}
        {catalogue.isError && <Alert tone="danger">{apiErrorMessage(catalogue.error, t)}</Alert>}
        {catalogue.data && catalogue.data.items.length === 0 && <p className="text-sm text-ink-muted">{t('skills.noMatch')}</p>}
        <ul className="flex flex-wrap gap-2">
          {catalogue.data?.items.map(skill => {
            const owned = ownedIds.has(skill.id)
            return (
              <li key={skill.id}>
                <button
                  type="button"
                  disabled={owned || add.isPending}
                  onClick={() => add.mutate({ skillId: skill.id, years: 0 })}
                  className="inline-flex min-h-10 items-center gap-1 rounded-full border border-line bg-surface-raised px-3 text-sm font-semibold hover:bg-surface-sunken disabled:opacity-60"
                >
                  {owned ? <Badge tone="brand">{t('skills.added')}</Badge> : <Plus aria-hidden className="size-4" />}
                  {skill.name}
                </button>
              </li>
            )
          })}
        </ul>
        {catalogue.data && catalogue.data.total > catalogue.data.items.length && (
          <p className="text-sm text-ink-muted">{t('skills.narrow', { count: catalogue.data.total })}</p>
        )}
      </section>
      {error && <Alert tone="danger">{apiErrorMessage(error, t)}</Alert>}
    </div>
  )
}
