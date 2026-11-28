import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import TrainerSelection from '../src/components/TrainerSelection'
import { scanTrainers } from '../src/api/trainers'
import { currentSession, prepareTraining, prepareSavedTraining, validSession } from '../src/api/sessions'
import { validHistory } from '../src/api/history'
import { readySession } from './trainingFixture'

const token = '66666666-1111-4444-8888-111111111111'
const device = { id: token, name: 'Bluetooth-Testtrainer (simuliert)', kind: 'ble_test' as const }
const response = (data: unknown, ok = true) => ({ ok, json: async () => data })

describe('trainer selection', () => {
  it('does not scan on render, sends only an explicit request and selects the opaque ID', async () => {
    const fetch = vi.fn().mockResolvedValue(response({ devices: [device] }))
    vi.stubGlobal('fetch', fetch)
    const onChange = vi.fn(), onBusy = vi.fn()
    const { unmount } = render(<TrainerSelection value={null} disabled={false} onChange={onChange} onBusy={onBusy} />)
    expect(fetch).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Bluetooth-Testtrainer suchen' }))
    await screen.findByRole('option', { name: device.name })
    expect(fetch).toHaveBeenCalledWith('/api/v1/trainers/scan', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ mode: 'ble_test' }),
    }))
    fireEvent.change(screen.getByLabelText('Trainer für die nächste Fahrt'), { target: { value: token } })
    expect(onChange).toHaveBeenLastCalledWith(token)
    unmount()
    expect(onChange).toHaveBeenLastCalledWith(null)
    expect(onBusy).toHaveBeenLastCalledWith(false)
  })

  it('explains disabled Bluetooth and an empty scan, and locks active-session selection', async () => {
    const fetch = vi.fn().mockResolvedValueOnce(response({ detail: { message: 'Bluetooth ist nicht aktiviert.' } }, false))
      .mockResolvedValue(response({ devices: [] }))
    vi.stubGlobal('fetch', fetch)
    const onChange = vi.fn(), onBusy = vi.fn()
    const { rerender } = render(<TrainerSelection value={null} disabled={false} onChange={onChange} onBusy={onBusy} />)
    fireEvent.click(screen.getByRole('button', { name: 'Bluetooth-Geräte suchen' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Bluetooth ist nicht aktiviert.')
    fireEvent.click(screen.getByRole('button', { name: 'Bluetooth-Testtrainer suchen' }))
    expect(await screen.findByText(/Keine FTMS-Trainer gefunden/)).toBeInTheDocument()
    rerender(<TrainerSelection value={null} disabled onChange={onChange} onBusy={onBusy} />)
    expect(screen.getByLabelText('Trainer für die nächste Fahrt')).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Bluetooth-Geräte suchen' })).toBeDisabled()
  })

  it('aborts a pending scan when the dialog closes', async () => {
    const fetch = vi.fn().mockImplementation(() => new Promise(() => {}))
    vi.stubGlobal('fetch', fetch)
    const onChange = vi.fn(), onBusy = vi.fn()
    const { unmount } = render(<TrainerSelection value={null} disabled={false} onChange={onChange} onBusy={onBusy} />)
    fireEvent.click(screen.getByRole('button', { name: 'Bluetooth-Testtrainer suchen' }))
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1))
    const signal = fetch.mock.calls[0][1].signal
    unmount()
    expect(signal.aborted).toBe(true)
    await act(async () => { await Promise.resolve() })
    expect(onBusy).toHaveBeenLastCalledWith(false)
  })

  it.each([{ devices: [{}] }, { devices: [{ ...device, id: 'raw mac address' }] },
    { devices: [{ ...device, kind: 'ble' }] }, {}])('rejects invalid discovery replies', async data => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(data)))
    await expect(scanTrainers('ble_test', new AbortController().signal)).rejects.toThrow('Ungültige Trainersuche')
  })

  it.each(['ble', 'ble_test'] as const)('supports %s source through upload and saved-route preparation', async trainer_type => {
    const state = { ...readySession, trainer_type }
    expect(validSession(state)).toBe(true)
    expect(validHistory({ trainer_type })).toBe(false)  // Source alone is not a valid archive record.
    const fetch = vi.fn().mockResolvedValue(response(state))
    vi.stubGlobal('fetch', fetch)
    const signal = new AbortController().signal
    expect((await currentSession(signal))?.trainer_type).toBe(trainer_type)
    await prepareTraining(new File(['<gpx/>'], 'test.gpx'), 0, 0, signal, token)
    expect(fetch.mock.calls[1][0]).toContain('trainer_id=' + token)
    await prepareSavedTraining(token, 0, 0, signal, token)
    expect(JSON.parse(fetch.mock.calls[2][1].body)).toMatchObject({ trainer_id: token, route_id: token })
  })
})
