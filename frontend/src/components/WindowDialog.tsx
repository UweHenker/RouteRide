import { useEffect, useId, useRef, type ReactNode } from 'react'

export default function WindowDialog({ title, children, onClose, busy = false }: {
  title: string; children: ReactNode; onClose: () => void; busy?: boolean
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const returnTo = useRef<Element | null>(null)
  const titleId = useId()
  useEffect(() => {
    returnTo.current = document.activeElement
    const node = dialog.current!
    node.showModal()
    return () => { node.close(); if (returnTo.current instanceof HTMLElement) returnTo.current.focus() }
  }, [])
  return <dialog ref={dialog} className="app-dialog" aria-labelledby={titleId}
    onCancel={event => { event.preventDefault(); if (!busy) onClose() }}>
    <header className="dialog-header"><h2 id={titleId}>{title}</h2>
      <button type="button" aria-label={`${title} schließen`} disabled={busy} onClick={onClose}>Schließen</button>
    </header>
    {children}
  </dialog>
}
