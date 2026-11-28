import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import MockTrainerControls from '../src/components/MockTrainerControls'
import { configureMockInputs, validSession } from '../src/api/sessions'
import { readySession } from './trainingFixture'

const session = { ...readySession, mock_inputs: { power_w: 150, cadence_rpm: 80, revision: 0 } }

describe('manual mock telemetry', () => {
  it('edits numbers and sliders locally, applying only on explicit submission', async () => {
    const apply = vi.fn().mockResolvedValue(session)
    const view = render(<MockTrainerControls session={session} disabled={false} onApply={apply} />)
    fireEvent.change(screen.getByLabelText('Mock-Leistung (W)'), { target: { value: '250' } })
    fireEvent.change(screen.getByLabelText('Kadenzregler'), { target: { value: '90' } })
    expect(screen.getByLabelText('Leistungsregler')).toHaveValue('250')
    expect(screen.getByLabelText('Mock-Kadenz (U/min)')).toHaveValue(90)
    expect(apply).not.toHaveBeenCalled()
    fireEvent.submit(view.container.querySelector('form')!)
    await waitFor(() => expect(apply).toHaveBeenCalledWith({ power_w: 250, cadence_rpm: 90 }))
  })
  it('allows zero watts while paused without sending a resume action', async () => {
    const apply = vi.fn().mockResolvedValue(undefined)
    render(<MockTrainerControls session={{ ...session, state: 'paused' }} disabled={false} onApply={apply} />)
    fireEvent.click(screen.getByRole('button', { name: 'Ausrollen · 0 W' }))
    await waitFor(() => expect(apply).toHaveBeenCalledExactlyOnceWith({ power_w: 0, cadence_rpm: 0 }))
    expect(screen.getByText(/Training bleibt pausiert/)).toBeVisible()
  })
  it.each(['finished', 'fault', 'disconnected'] as const)('locks a terminal session: %s', state => {
    render(<MockTrainerControls session={{ ...session, state }} disabled={false} onApply={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Mock-Werte übernehmen' })).toBeDisabled()
    expect(screen.getByLabelText('Mock-Leistung (W)')).toBeDisabled()
  })
  it.each([true, false])('locks unavailable control or a non-mock source: %s', disabled => {
    render(<MockTrainerControls session={disabled ? session : { ...session, trainer_type: 'ble_test' }}
      disabled={disabled} onApply={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Ausrollen · 0 W' })).toBeDisabled()
  })
  it('blocks duplicate commands while one is pending and reports failures', async () => {
    let done!: () => void
    const apply = vi.fn(() => new Promise<undefined>(resolve => { done = () => resolve(undefined) }))
    render(<MockTrainerControls session={session} disabled={false} onApply={apply} />)
    fireEvent.click(screen.getByRole('button', { name: 'Schneller · 300 W' }))
    expect(screen.getByRole('button', { name: 'Anfahren · 150 W' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Anfahren · 150 W' }))
    expect(apply).toHaveBeenCalledTimes(1)
    await act(async () => done())
    apply.mockImplementationOnce(() => Promise.reject(new Error('Steuerung inzwischen verloren.')))
    fireEvent.click(screen.getByRole('button', { name: 'Anfahren · 150 W' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Steuerung inzwischen verloren')
  })
  it('preserves a draft through live samples and rejects an out of range value', async () => {
    const apply = vi.fn()
    const view = render(<MockTrainerControls session={session} disabled={false} onApply={apply} />)
    fireEvent.change(screen.getByLabelText('Mock-Leistung (W)'), { target: { value: '1001' } })
    view.rerender(<MockTrainerControls session={{ ...session, power_w: 200 }} disabled={false} onApply={apply} />)
    expect(screen.getByLabelText('Mock-Leistung (W)')).toHaveValue(1001)
    fireEvent.submit(view.container.querySelector('form')!)
    expect(await screen.findByRole('alert')).toHaveTextContent('0 bis 1000 W')
    expect(apply).not.toHaveBeenCalled()
  })
  it('uses the session endpoint and validates response control values', async () => {
    const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify(session)))
    vi.stubGlobal('fetch', fetch)
    expect(await configureMockInputs(session.id, { power_w: 0, cadence_rpm: 0 }, new AbortController().signal)).toEqual(session)
    expect(fetch.mock.calls[0][0]).toBe('/api/v1/sessions/' + session.id + '/mock-inputs')
    expect(fetch.mock.calls[0][1].method).toBe('PUT')
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ power_w: 0, cadence_rpm: 0 })
    expect(validSession({ ...session, mock_inputs: { power_w: NaN, cadence_rpm: 80, revision: 0 } })).toBe(false)
    expect(validSession({ ...session, mock_inputs: { power_w: 150, cadence_rpm: 80, revision: -1 } })).toBe(false)
    expect(validSession({ ...session, trainer_type: 'ble' })).toBe(false)
    expect(validSession({ ...session, trainer_type: 'ble', mock_inputs: null })).toBe(true)
  })
})
