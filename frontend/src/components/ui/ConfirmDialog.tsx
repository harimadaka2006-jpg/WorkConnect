import { useEffect, useRef, type ReactNode } from 'react'
import { Button } from './Button'

/** Accessible confirmation built on the native <dialog> (focus trap + Esc). */
export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  cancelLabel,
  onConfirm,
  onCancel,
  busy = false,
  tone = 'danger',
}: {
  open: boolean
  title: ReactNode
  children?: ReactNode
  confirmLabel: string
  cancelLabel: string
  onConfirm: () => void
  onCancel: () => void
  busy?: boolean
  tone?: 'danger' | 'primary'
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) {
      if (typeof dialog.showModal === 'function') dialog.showModal()
      else dialog.setAttribute('open', '')
    } else if (!open && dialog.open) {
      if (typeof dialog.close === 'function') dialog.close()
      else dialog.removeAttribute('open')
    }
  }, [open])
  return (
    <dialog
      ref={ref}
      aria-labelledby="confirm-title"
      onCancel={event => {
        event.preventDefault()
        if (!busy) onCancel()
      }}
      className="m-auto w-[min(92vw,28rem)] rounded-2xl border border-line bg-surface-raised p-5 text-ink backdrop:bg-black/50"
    >
      <h2 id="confirm-title" className="text-lg font-bold">
        {title}
      </h2>
      {children && <div className="mt-2 text-sm text-ink-muted">{children}</div>}
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <Button variant="secondary" onClick={onCancel} disabled={busy}>
          {cancelLabel}
        </Button>
        <Button variant={tone} onClick={onConfirm} loading={busy}>
          {confirmLabel}
        </Button>
      </div>
    </dialog>
  )
}
