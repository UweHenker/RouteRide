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

test('shows Automatik by default and explains it without on-screen buttons', () => {
  render(<GearControls session={gearSession} stale={false} />)
  expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent('Automatik · Gang 12 / 24')
  expect(screen.getByText(/Automatik schaltet nach Trittfrequenz und Last: schwerer über 92 U\/min oder schon ab 80 U\/min bei unter 100 W; leichter unter 70 U\/min oder schon unter 75 U\/min ab 180 W\. Nach einem Schaltvorgang am Zwift Click übernimmt die Automatik nach 10 s wieder\./)).toBeInTheDocument()
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
})

test('after a Click shift the countdown stands in the same line as the gear (#173)', () => {
  const manual: TrainingSession = { ...gearSession, gear: { ...gearSession.gear, shift_mode: 'manual', auto_resume_s: 9.2, number: 13 } }
  const { container } = render(<GearControls session={manual} stale={false} />)
  const line = container.querySelector('.gear-display')!
  expect(line).toHaveTextContent(/^Manuell · Gang 13 \/ 24\s*· Automatik in 10 s$/)
  expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent(/^Manuell · Gang 13 \/ 24$/) // seconds are not announced
  expect(line.querySelector('.auto-countdown strong')).toHaveTextContent(/^10$/)
  expect(screen.getByText('früher bei über 92 U/min')).toBeInTheDocument()
})

test('mock route simulation without gear load shows no automatic hint', () => {
  render(<GearControls session={readySession} stale={false} />)
  expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent(/^Gang 12 \/ 24$/)
  expect(screen.queryByText(/Automatik/)).toBeNull()
})
