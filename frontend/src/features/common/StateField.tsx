import { forwardRef } from 'react'
import { useTranslation } from 'react-i18next'
import { SelectField, type SelectFieldProps } from '../../components/ui/Field'
import { INDIAN_STATES, UNION_TERRITORIES } from '../../lib/indianStates'

const LISTED: ReadonlySet<string> = new Set<string>([...INDIAN_STATES, ...UNION_TERRITORIES])

/**
 * State / union territory picker, so the same spelling is used everywhere and
 * filters match. A saved value that is not on the list (typed before the list
 * existed) is still offered, marked "as saved", so nothing is lost.
 */
export const StateField = forwardRef<
  HTMLSelectElement,
  Omit<SelectFieldProps, 'label' | 'children'> & { label?: string; anyLabel?: string; currentValue?: string }
>(function StateField({ label, anyLabel, currentValue, ...rest }, ref) {
  const { t } = useTranslation()
  const extra = currentValue && !LISTED.has(currentValue) ? currentValue : null
  return (
    <SelectField ref={ref} label={label ?? t('search.state')} autoComplete="address-level1" {...rest}>
      <option value="">{anyLabel ?? t('states.choose')}</option>
      {extra && <option value={extra}>{t('states.asSaved', { value: extra })}</option>}
      <optgroup label={t('states.states')}>
        {INDIAN_STATES.map(name => (
          <option key={name} value={name}>
            {name}
          </option>
        ))}
      </optgroup>
      <optgroup label={t('states.territories')}>
        {UNION_TERRITORIES.map(name => (
          <option key={name} value={name}>
            {name}
          </option>
        ))}
      </optgroup>
    </SelectField>
  )
})
