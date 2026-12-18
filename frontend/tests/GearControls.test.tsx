import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import GearControls from '../src/components/GearControls'
import { AccessContext } from '../src/features/accessContext'
import { readySession, pausedSession } from './trainingFixture'

const props = () => ({ session: readySession, stale: false, busy: false, onShift: vi.fn() })
describe('virtual gear controls', () => {
  it('shows the current gear and sends relative user input without Click', () => {
    const p = props()
    render(<GearControls {...p} />)
    expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent('Gang 12 / 24')
    fireEvent.click(screen.getByRole('button', { name: 'Einen Gang hochschalten' }))
    expect(p.onShift).toHaveBeenCalledWith({ direction: 1 })
    fireEvent.click(screen.getByRole('button', { name: 'Einen Gang herunterschalten' }))
    expect(p.onShift).toHaveBeenLastCalledWith({ direction: -1 })
    expect(screen.queryByText(/24 Gänge konfigurieren/)).not.toBeInTheDocument()
  })
  it.each([1, 24])('disables shifting beyond boundary %s', number => {
    const p = props()
    render(<GearControls {...p} session={{ ...readySession, gear: { ...readySession.gear, number } }} />)
    expect(screen.getByRole('button', { name: number === 1 ? 'Einen Gang herunterschalten' : 'Einen Gang hochschalten' })).toBeDisabled()
  })
  it.each(['paused', 'fault', 'finished'] as const)('blocks changes in %s', state => {
    render(<GearControls {...props()} session={{ ...pausedSession, state }} />)
    expect(screen.getByRole('button', { name: 'Einen Gang hochschalten' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Einen Gang herunterschalten' })).toBeDisabled()
  })
  it('blocks readers, busy commands and stale values', () => {
    const p = props()
    const view = render(<AccessContext.Provider value={{ canControl: false }}><GearControls {...p} /></AccessContext.Provider>)
    expect(screen.getByRole('button', { name: 'Einen Gang hochschalten' })).toBeDisabled()
    view.rerender(<GearControls {...p} busy />)
    expect(screen.getByRole('button', { name: 'Einen Gang hochschalten' })).toBeDisabled()
    view.rerender(<GearControls {...p} stale />)
    expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent('Unbekannt')
    expect(screen.getByRole('button', { name: 'Einen Gang hochschalten' })).toBeDisabled()
  })
})
