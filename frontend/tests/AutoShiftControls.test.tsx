import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import GearControls from '../src/components/GearControls'
import type { TrainingSession } from '../src/api/sessions'
import { readySession } from './trainingFixture'

const gearSession: TrainingSession = {
  ...readySession, trainer_type: 'ble_gear',
  gear: { ...readySession.gear, load_strategy: 'ftms_gear', shift_mode: 'auto' },
  load: { ...readySession.load, mode: 'ftms_gear', max_torque_nm: 45 },
}

test('shows Automatik by default without on-screen buttons or rule text', () => {
  render(<GearControls session={gearSession} stale={false} />)
  expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent(/^Gang 12 \/ 24$/)
  expect(screen.getByText('Automatik', { exact: true })).toHaveClass('mode-badge', 'mode-auto')
  expect(screen.queryByText(/Automatik schaltet nach Trittfrequenz/)).not.toBeInTheDocument()
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
})

test('after a Click shift the countdown stands in the same line as the gear (#173)', () => {
  const manual: TrainingSession = { ...gearSession, gear: { ...gearSession.gear, shift_mode: 'manual', auto_resume_s: 9.2, number: 13 } }
  const { container } = render(<GearControls session={manual} stale={false} />)
  const line = container.querySelector('.gear-display')!
  expect(line).toHaveTextContent(/^Gang 13 \/ 24\s*· Automatik in 10 s$/)
  expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent(/^Gang 13 \/ 24$/) // seconds are not announced
  expect(screen.getByText('Manuell', { exact: true })).toHaveClass('mode-badge')
  expect(line.querySelector('.auto-countdown strong')).toHaveTextContent(/^10$/)
  expect(screen.getByText('früher bei über 92 U/min')).toBeInTheDocument()
})

test('mock route simulation without gear load shows no automatic hint', () => {
  render(<GearControls session={readySession} stale={false} />)
  expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent(/^Gang 12 \/ 24$/)
  expect(screen.queryByText(/Automatik/)).toBeNull()
})
