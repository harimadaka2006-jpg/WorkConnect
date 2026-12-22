import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Pencil, Plus, Trash2 } from 'lucide-react'
import type { SkillResponse } from '../../types/contracts'
import { useAdminSkills, useSkillAdmin } from './queries'
import { useCategories } from '../jobs/queries'
import { categoryLabel } from '../jobs/categoryLabel'
import { Alert, Card, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { SelectField, TextField } from '../../components/ui/Field'
import { Pager } from '../../components/ui/Tabs'
import { Modal } from '../../components/ui/Modal'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { apiErrorMessage } from '../../lib/apiErrorMessage'

function SkillDialog({ skill, onClose }: { skill: SkillResponse | null; onClose: () => void }) {
  const { t } = useTranslation()
  const categories = useCategories()
  const { create, update } = useSkillAdmin()
  const [name, setName] = useState(skill?.name ?? '')
  const [category, setCategory] = useState(skill?.category ?? '')
  const mutation = skill ? update : create
  const valid = name.trim().length >= 2 && name.trim().length <= 150 && category !== ''
  function save() {
    if (skill) update.mutate({ id: skill.id, body: { name: name.trim(), category } }, { onSuccess: onClose })
    else create.mutate({ name: name.trim(), category }, { onSuccess: onClose })
  }
  return (
    <Modal
      open
      title={skill ? t('admin.editSkill') : t('admin.newSkill')}
      busy={mutation.isPending}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>{t('common.cancel')}</Button>
          <Button onClick={save} disabled={!valid} loading={mutation.isPending}>{t('common.save')}</Button>
        </>
      }
    >
      <TextField label={t('admin.skillName')} value={name} minLength={2} maxLength={150} onChange={e => setName(e.target.value)} />
      <SelectField label={t('search.category')} value={category} onChange={e => setCategory(e.target.value)}>
        <option value="">{t('admin.chooseCategory')}</option>
        {categories.data?.map(c => <option key={c} value={c}>{categoryLabel(t, c)}</option>)}
      </SelectField>
      {mutation.isError && <Alert tone="danger">{apiErrorMessage(mutation.error, t)}</Alert>}
    </Modal>
  )
}

export function SkillsAdmin() {
  const { t } = useTranslation()
  const categories = useCategories()
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [page, setPage] = useState(1)
  const list = useAdminSkills(search, category, page)
  const { remove } = useSkillAdmin()
  const [editing, setEditing] = useState<SkillResponse | null | 'new'>(null)
  const [deleting, setDeleting] = useState<SkillResponse | null>(null)
  return (
    <Card className="space-y-3">
      <div className="flex flex-wrap items-end gap-3">
        <TextField containerClassName="min-w-48 flex-1" label={t('skills.searchLabel')} value={search} onChange={e => { setSearch(e.target.value); setPage(1) }} />
        <SelectField containerClassName="min-w-48" label={t('search.category')} value={category} onChange={e => { setCategory(e.target.value); setPage(1) }}>
          <option value="">{t('search.allCategories')}</option>
          {categories.data?.map(c => <option key={c} value={c}>{categoryLabel(t, c)}</option>)}
        </SelectField>
        <Button onClick={() => setEditing('new')}>
          <Plus aria-hidden className="size-4" />
          {t('admin.newSkill')}
        </Button>
      </div>
      {remove.isError && <Alert tone="danger">{apiErrorMessage(remove.error, t)}</Alert>}
      {list.isPending && <Skeleton className="h-60 w-full" />}
      {list.isError && <Alert tone="danger">{apiErrorMessage(list.error, t)}</Alert>}
      {list.data && (
        <>
          <p className="text-sm text-ink-muted">{t('admin.skillCount', { count: list.data.total })}</p>
          <ul className="divide-y divide-line rounded-xl border border-line">
            {list.data.items.map(skill => (
              <li key={skill.id} className="flex items-center gap-2 px-3 py-2">
                <span className="min-w-0 flex-1">
                  <span className="font-semibold">{skill.name}</span>
                  <span className="block text-xs text-ink-muted">{categoryLabel(t, skill.category)}</span>
                </span>
                <Button size="sm" variant="ghost" aria-label={t('admin.editNamed', { name: skill.name })} onClick={() => setEditing(skill)}>
                  <Pencil aria-hidden className="size-4" />
                </Button>
                <Button size="sm" variant="ghost" aria-label={t('admin.deleteNamed', { name: skill.name })} onClick={() => setDeleting(skill)}>
                  <Trash2 aria-hidden className="size-4" />
                </Button>
              </li>
            ))}
          </ul>
          <Pager page={page} total={list.data.total} pageSize={25} busy={list.isFetching} onPage={setPage} />
        </>
      )}
      {editing && <SkillDialog skill={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />}
      <ConfirmDialog
        open={deleting !== null}
        title={t('admin.deleteConfirm', { name: deleting?.name ?? '' })}
        confirmLabel={t('admin.delete')}
        cancelLabel={t('common.cancel')}
        busy={remove.isPending}
        onCancel={() => setDeleting(null)}
        onConfirm={() => deleting && remove.mutate(deleting.id, { onSettled: () => setDeleting(null) })}
      >
        {t('admin.deleteHelp')}
      </ConfirmDialog>
    </Card>
  )
}
