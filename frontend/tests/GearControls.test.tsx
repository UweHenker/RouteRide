import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import GearControls from '../src/components/GearControls'
import { AccessContext } from '../src/features/accessContext'
import { readySession, pausedSession } from './trainingFixture'

const props = () => ({ session: readySession, stale: false, busy: false, onShift: vi.fn(), onConfigure: vi.fn() })
describe('virtual gear controls', () => {
  it('shows the current gear and sends relative user input without Click', () => {
    const p = props()
    render(<GearControls {...p} />)
    expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent('Gang 12 / 24')
    fireEvent.click(screen.getByRole('button', { name: 'Einen Gang hochschalten' }))
    expect(p.onShift).toHaveBeenCalledWith({ direction: 1 })
    fireEvent.click(screen.getByRole('button', { name: 'Einen Gang herunterschalten' }))
    expect(p.onShift).toHaveBeenLastCalledWith({ direction: -1 })
    expect(screen.getByText(/verändert in der Streckensimulation keine Trainerlast/)).toBeInTheDocument()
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
  it('validates all 24 configured ratios and the start gear before applying', () => {
    const p = props()
    render(<GearControls {...p} />)
    fireEvent.click(screen.getByText('24 Gänge konfigurieren (vor Trainingsstart)'))
    const ratios = screen.getByLabelText(/24 Übersetzungen:/)
    fireEvent.change(ratios, { target: { value: '1 1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Getriebe übernehmen' }))
    expect(screen.getByRole('alert')).toHaveTextContent('24 positive, streng steigende')
    expect(p.onConfigure).not.toHaveBeenCalled()
    fireEvent.change(ratios, { target: { value: Array.from({ length: 24 }, (_, i) => i + 1).join(' ') } })
    fireEvent.change(screen.getByLabelText('Startgang'), { target: { value: '4' } })
    fireEvent.click(screen.getByRole('button', { name: 'Getriebe übernehmen' }))
    expect(p.onConfigure).toHaveBeenCalledWith({ ratios: Array.from({ length: 24 }, (_, i) => i + 1), start_gear: 4 })
  })
})
