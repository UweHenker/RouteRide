import { render, screen, fireEvent } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import GearControls from '../src/components/GearControls'
import type { TrainingSession } from '../src/api/sessions'
import { readySession } from './trainingFixture'

const gearSession: TrainingSession = {
  ...readySession, trainer_type: 'ble_gear',
  gear: { ...readySession.gear, load_strategy: 'ftms_gear', shift_mode: 'auto' },
  load: { ...readySession.load, mode: 'ftms_gear', max_torque_nm: 45 },
}

test('shows Automatik by default and +/- still shift gears', () => {
  const onShift = vi.fn()
  render(<GearControls view="shift" session={gearSession} busy={false} stale={false} onShift={onShift} />)
  expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent('Automatik · Gang 12 / 24')
  expect(screen.getByText('Automatik hält 80–95 U/min. Selbst schalten übernimmt für 15 s.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Einen Gang hochschalten' }))
  expect(onShift).toHaveBeenCalledWith({ direction: 1 })
})

test('after a manual shift shows the countdown back to Automatik', () => {
  const manual: TrainingSession = { ...gearSession, gear: { ...gearSession.gear, shift_mode: 'manual', auto_resume_s: 24.2, number: 13 } }
  render(<GearControls view="shift" session={manual} busy={false} stale={false} onShift={() => {}} />)
  expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent('Manuell · Gang 13 / 24')
  expect(screen.getByText('Automatik übernimmt wieder in 25 s ohne Schalten.')).toBeInTheDocument()
})

test('mock route simulation without gear load shows no automatic hint', () => {
  render(<GearControls view="shift" session={readySession} busy={false} stale={false} onShift={() => {}} />)
  expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent(/^Gang 12 \/ 24$/)
  expect(screen.queryByText(/Automatik/)).toBeNull()
})
