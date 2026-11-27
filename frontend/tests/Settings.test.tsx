import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import TrainingSettings from '../src/components/TrainingSettings'
import { settingsRequest } from '../src/api/settings'
import { AccessContext } from '../src/features/accessContext'
import { readySession } from './trainingFixture'

const initial = readySession.settings
const response = (data: unknown, status = 200) => ({ ok: status < 400, status, json: async () => data })
describe('personal training settings', () => {
  it('loads and explicitly saves a versioned configuration', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(response(initial))
      .mockResolvedValue(response({ ...initial, rider_mass_kg: 100, total_mass_kg: 110, revision: 1 }))
    vi.stubGlobal('fetch', fetchMock)
    render(<TrainingSettings />)
    const input = await screen.findByLabelText(/Fahrergewicht/)
    fireEvent.change(input, { target: { value: '100' } })
    expect(fetchMock).toHaveBeenCalledTimes(1)
    fireEvent.click(screen.getByRole('button', { name: 'Einstellungen speichern' }))
    expect(await screen.findByRole('status')).toHaveTextContent('nächsten Vorbereitung')
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ rider_mass_kg: 100, bike_mass_kg: 10,
      crr: 0.004, grade_factor: 1, expected_revision: 0 })
  })
  it('keeps the draft after a revision conflict and offers an explicit reload', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(response(initial))
      .mockResolvedValueOnce(response({ detail: { message: 'Bitte neu laden.' } }, 409))
      .mockResolvedValue(response({ ...initial, rider_mass_kg: 90, total_mass_kg: 100, revision: 1 })))
    render(<TrainingSettings />)
    fireEvent.change(await screen.findByLabelText(/Fahrergewicht/), { target: { value: '100' } })
    fireEvent.click(screen.getByRole('button', { name: 'Einstellungen speichern' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Bitte neu laden.')
    expect(screen.getByLabelText(/Fahrergewicht/)).toHaveValue(100)
    fireEvent.click(screen.getByRole('button', { name: 'Gespeicherte Werte neu laden' }))
    await waitFor(() => expect(screen.getByLabelText(/Fahrergewicht/)).toHaveValue(90))
  })
  it('disables editing in a reader browser', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(initial)))
    render(<AccessContext.Provider value={{ canControl: false }}><TrainingSettings /></AccessContext.Provider>)
    expect(await screen.findByLabelText(/Fahrergewicht/)).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Einstellungen speichern' })).toBeDisabled()
  })
  it.each([{ ...initial, rider_mass_kg: -1 }, { ...initial, total_mass_kg: 90 },
    { ...initial, crr: NaN }, { ...initial, grade_factor: 3 }, { ...initial, revision: 1.5 }])(
    'rejects invalid settings responses', async value => {
      vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(value)))
      await expect(settingsRequest(new AbortController().signal)).rejects.toThrow('Ungültige Trainingseinstellungen')
    })
})
