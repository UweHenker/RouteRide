import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import RouteLibrary from '../src/components/RouteLibrary'
import { deleteRoute, listRoutes, loadRoute } from '../src/api/library'
import { savedRoute } from './libraryFixture'
import { profile } from './profileFixture'

vi.mock('../src/api/library', () => ({ deleteRoute: vi.fn(), listRoutes: vi.fn(), loadRoute: vi.fn() }))
const detail = { route: savedRoute, profile, warnings: [] }
const props = () => ({ revision: 0, selectedId: null as string | null, activeId: null as string | null,
  trainingActive: false, onChoose: vi.fn(), onLoaded: vi.fn(), onDeleted: vi.fn() })
beforeEach(() => {
  vi.mocked(listRoutes).mockReset().mockResolvedValue({ routes: [savedRoute], next_offset: null })
  vi.mocked(loadRoute).mockReset().mockResolvedValue(detail)
  vi.mocked(deleteRoute).mockReset().mockResolvedValue()
})
describe('saved route selection and safe deletion', () => {
  it('loads metadata and requires a selection before loading the profile', async () => {
    const p = props()
    const view = render(<RouteLibrary {...p} />)
    expect(await screen.findByText(savedRoute.name)).toBeInTheDocument()
    expect(loadRoute).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Strecke auswählen: ' + savedRoute.name }))
    expect(p.onChoose).toHaveBeenCalledWith(savedRoute.id)
    view.rerender(<RouteLibrary {...p} selectedId={savedRoute.id} />)
    await waitFor(() => expect(p.onLoaded).toHaveBeenCalledWith(detail))
    expect(screen.getByText('Ausgewählt: ' + savedRoute.name)).toBeInTheDocument()
  })
  it('does not delete before confirmation, supports cancel, then refreshes', async () => {
    const p = props()
    render(<RouteLibrary {...p} />)
    const button = await screen.findByRole('button', { name: 'Strecke löschen: ' + savedRoute.name })
    fireEvent.click(button)
    expect(deleteRoute).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Abbrechen' }))
    expect(screen.queryByRole('button', { name: 'Endgültig löschen' })).not.toBeInTheDocument()
    fireEvent.click(button)
    fireEvent.click(screen.getByRole('button', { name: 'Endgültig löschen' }))
    await waitFor(() => expect(p.onDeleted).toHaveBeenCalledWith(savedRoute.id))
    expect(deleteRoute).toHaveBeenCalledWith(savedRoute.id, expect.any(AbortSignal))
  })
  it('blocks deletion of the active route and displays server conflict errors', async () => {
    const p = props()
    const view = render(<RouteLibrary {...p} activeId={savedRoute.id} trainingActive />)
    expect(await screen.findByRole('button', { name: 'Strecke löschen: ' + savedRoute.name })).toBeDisabled()
    view.rerender(<RouteLibrary {...p} />)
    vi.mocked(deleteRoute).mockRejectedValue(new Error('Training zuerst beenden.'))
    fireEvent.click(screen.getByRole('button', { name: 'Strecke löschen: ' + savedRoute.name }))
    fireEvent.click(screen.getByRole('button', { name: 'Endgültig löschen' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Training zuerst beenden.')
    expect(p.onDeleted).not.toHaveBeenCalled()
  })
  it('offers bounded pagination and retries library failures', async () => {
    vi.mocked(listRoutes).mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce({ routes: [savedRoute], next_offset: 25 })
      .mockResolvedValue({ routes: [savedRoute], next_offset: null })
    render(<RouteLibrary {...props()} />)
    expect(await screen.findByRole('alert')).toHaveTextContent('offline')
    fireEvent.click(screen.getByRole('button', { name: 'Bibliothek aktualisieren' }))
    const next = await screen.findByRole('button', { name: 'Nächste Seite' })
    fireEvent.click(next)
    await waitFor(() => expect(listRoutes).toHaveBeenCalledWith(25, expect.any(AbortSignal)))
    expect(await screen.findByRole('button', { name: 'Nächste Seite' })).toBeDisabled()
  })
  it('aborts a pending profile and ignores a response after another selection', async () => {
    let resolve!: (value: typeof detail) => void
    vi.mocked(loadRoute).mockReturnValue(new Promise(r => { resolve = r }))
    const p = props()
    const view = render(<RouteLibrary {...p} selectedId={savedRoute.id} />)
    const signal = vi.mocked(loadRoute).mock.calls[0][1]
    view.rerender(<RouteLibrary {...p} selectedId={null} />)
    expect(signal.aborted).toBe(true)
    await act(async () => resolve(detail))
    expect(p.onLoaded).not.toHaveBeenCalled()
    expect(screen.queryByText('Ausgewählt: ' + savedRoute.name)).not.toBeInTheDocument()
  })
})
