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
  render(<GearControls session={gearSession} busy={false} stale={false} onShift={onShift} />)
  expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent('Automatik · Gang 12 / 24')
  expect(screen.getByText(/Automatik schaltet nach Trittfrequenz und Last: schwerer über 92 U\/min oder schon ab 80 U\/min bei unter 100 W; leichter unter 70 U\/min oder schon unter 75 U\/min ab 180 W\. Selbst schalten übernimmt für 10 s\./)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Einen Gang hochschalten' }))
  expect(onShift).toHaveBeenCalledWith({ direction: 1 })
})

test('after a manual shift shows the countdown back to Automatik', () => {
  const manual: TrainingSession = { ...gearSession, gear: { ...gearSession.gear, shift_mode: 'manual', auto_resume_s: 9.2, number: 13 } }
  render(<GearControls session={manual} busy={false} stale={false} onShift={() => {}} />)
  expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent('Manuell · Gang 13 / 24')
  expect(screen.getByText('10 s')).toBeInTheDocument()
  expect(screen.getByText('früher bei über 92 U/min')).toBeInTheDocument()
})

test('mock route simulation without gear load shows no automatic hint', () => {
  render(<GearControls session={readySession} busy={false} stale={false} onShift={() => {}} />)
  expect(screen.getByLabelText('Aktueller Gang')).toHaveTextContent(/^Gang 12 \/ 24$/)
  expect(screen.queryByText(/Automatik/)).toBeNull()
})
