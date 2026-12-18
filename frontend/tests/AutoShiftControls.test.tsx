import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import GearControls from '../src/components/GearControls'
import type { TrainingSession } from '../src/api/sessions'
import { readySession } from './trainingFixture'

const gearSession: TrainingSession = {
  ...readySession, trainer_type: 'ble_gear',
  gear: { ...readySession.gear, load_strategy: 'ftms_gear' },
  load: { ...readySession.load, mode: 'ftms_gear', max_torque_nm: 45 },
}

test('switches to Automatik only with gear load', () => {
  const onShiftMode = vi.fn()
  const { rerender } = render(<GearControls view="shift" session={gearSession} busy={false} stale={false}
    onShift={() => {}} onShiftMode={onShiftMode} />)
  expect(screen.getByRole('button', { name: 'Manuell' })).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(screen.getByRole('button', { name: 'Automatik' }))
  expect(onShiftMode).toHaveBeenCalledWith('auto')
  rerender(<GearControls view="shift" session={readySession} busy={false} stale={false}
    onShift={() => {}} onShiftMode={onShiftMode} />)
  expect(screen.queryByRole('button', { name: 'Automatik' })).toBeNull()
})

test('in Automatik +/- move the target cadence and the band is shown', () => {
  const onShift = vi.fn()
  const auto: TrainingSession = { ...gearSession, gear: { ...gearSession.gear, shift_mode: 'auto', cadence_band: [75, 90], number: 14 } }
  render(<GearControls view="shift" session={auto} busy={false} stale={false} onShift={onShift} onShiftMode={() => {}} />)
  expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent('Automatik · Gang 14 / 24')
  expect(screen.getByText(/Ziel-Trittfrequenz 75–90 U\/min/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Ziel-Trittfrequenz senken (schwerer)' }))
  expect(onShift).toHaveBeenCalledWith({ direction: 1 })
  expect(screen.getByRole('button', { name: 'Automatik' })).toHaveAttribute('aria-pressed', 'true')
})
