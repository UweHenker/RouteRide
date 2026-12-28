import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import TrainingPanel, { type TrainingCandidate } from '../src/components/TrainingPanel'
import useLiveSession from '../src/features/useLiveSession'
import { currentSession, prepareTraining, trainingProfile } from '../src/api/sessions'
import { subscribeLive } from '../src/api/live'
import { ADDRESS_KEY, CONNECTION_KEY, matchingTrainers, storedAddress, storedConnection, validAddress } from '../src/features/trainerConnection'
import { trainerPreparationMessage } from '../src/features/trainerPreparation'
import type { TrainerChoice } from '../src/api/trainers'
import { profile } from './profileFixture'
import { readySession } from './trainingFixture'

vi.mock('../src/api/sessions', () => ({
  currentSession: vi.fn(), prepareTraining: vi.fn(), prepareSavedTraining: vi.fn(), trainingAction: vi.fn(),
  trainingProfile: vi.fn(),
}))
vi.mock('../src/api/live', () => ({ subscribeLive: vi.fn(() => () => {}), LIVE_TIMEOUT_MS: 5000 }))

const candidate = { file: new File(['<gpx/>'], 'test.gpx'), profile }
const ID = '66666666-1111-4444-8888-111111111111'
const device = (name: string, id = ID): TrainerChoice => ({ id, name, kind: 'wifi_gear' })
let scans: unknown[]
let answer: () => { ok: boolean; body: unknown }
let preferred: string | null

function Panel({ candidate }: { candidate: TrainingCandidate | null }) {
  return <TrainingPanel candidate={candidate} feed={useLiveSession()} />
}
const settings = async () => {
  const importDialog = screen.queryByRole('button', { name: 'Zurück zum Training' })
  if (importDialog) fireEvent.click(importDialog)
  fireEvent.click(screen.getByRole('button', { name: 'Einstellungen' }))
  return screen.findByRole('dialog', { name: 'Einstellungen' })
}

beforeEach(() => {
  window.localStorage.clear()
  scans = []
  preferred = null
  answer = () => ({ ok: true, body: { devices: [device('KICKR-CORE-809F')] } })
  vi.mocked(subscribeLive).mockClear()
  vi.mocked(trainingProfile).mockReset().mockResolvedValue(profile)
  vi.mocked(currentSession).mockReset().mockResolvedValue(null)
  vi.mocked(prepareTraining).mockReset().mockResolvedValue({ ...readySession, trainer_type: 'wifi_gear' })
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith('/trainers/scan')) {
      scans.push(JSON.parse(String(init?.body)))
      const { ok, body } = answer()
      return { ok, json: async () => body }
    }
    return { ok: true, json: async () => preferred ? { bluetooth_enabled: true, preferred_trainer: preferred } : { bluetooth_enabled: false } }
  }))
})
afterEach(() => { window.localStorage.clear(); vi.unstubAllGlobals() })

describe('WLAN connection (#256)', () => {
  it('stays with Bluetooth until WLAN is chosen, then stores the choice and searches', async () => {
    const { unmount } = render(<Panel candidate={null} />)
    const dialog = await settings()
    await waitFor(() => expect(within(dialog).getByLabelText('Bluetooth')).toBeEnabled())
    expect(within(dialog).getByLabelText('Bluetooth')).toBeChecked()
    expect(within(dialog).queryByLabelText(/IP-Adresse des Trainers/)).not.toBeInTheDocument()
    expect(scans).toEqual([])
    fireEvent.click(within(dialog).getByLabelText(/WLAN/))
    await waitFor(() => expect(scans).toEqual([{ mode: 'wifi_gear' }]))
    expect(window.localStorage.getItem(CONNECTION_KEY)).toBe('wifi')
    expect(within(dialog).getByRole('option', { name: /nur über Bluetooth/ })).toBeDisabled()
    unmount()
    // The next start uses WLAN again.
    render(<Panel candidate={null} />)
    await waitFor(() => expect(scans).toHaveLength(2))
    expect(await screen.findByText('KICKR-CORE-809F bereit.')).toBeInTheDocument()
  })
  it('prepares a loaded route over WLAN without Bluetooth', async () => {
    window.localStorage.setItem(CONNECTION_KEY, 'wifi')
    render(<Panel candidate={candidate} />)
    await waitFor(() => expect(prepareTraining).toHaveBeenCalledWith(candidate.file, 0, 0, expect.any(AbortSignal), ID))
    expect(await screen.findByText('Bereit', { exact: true })).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Trainerverbindung' })).toHaveTextContent('WLAN · virtuelle Schaltung mit Trainerlast · verbunden')
    expect(screen.getByRole('region', { name: 'Streckentraining mit WLAN-Trainer' })).toBeInTheDocument()
  })
  it('explains an unsuccessful search and uses a typed address', async () => {
    window.localStorage.setItem(CONNECTION_KEY, 'wifi')
    answer = () => ({ ok: true, body: { devices: [] } })
    render(<Panel candidate={candidate} />)
    expect((await screen.findAllByText(/im WLAN nicht gefunden/)).length).toBeGreaterThan(0)
    expect(screen.getByRole('list', { name: 'Trainerverbindung' })).toHaveTextContent(/nicht gefunden\.$/) // short in the header
    const dialog = await settings()
    const field = within(dialog).getByLabelText(/IP-Adresse des Trainers/)
    const search = within(dialog).getByRole('button', { name: 'Trainer suchen' })
    fireEvent.change(field, { target: { value: '192.168.1.400' } })
    fireEvent.click(search)
    expect(within(dialog).getByText(/Bitte eine IP-Adresse wie/)).toBeInTheDocument()
    expect(scans).toHaveLength(1)
    answer = () => ({ ok: true, body: { devices: [device('WLAN-Trainer 192.168.1.20')] } })
    fireEvent.change(field, { target: { value: ' 192.168.1.20 ' } })
    fireEvent.click(search)
    await waitFor(() => expect(scans.at(-1)).toEqual({ mode: 'wifi_gear', address: '192.168.1.20' }))
    expect(storedAddress()).toBe('192.168.1.20')
    fireEvent.click(screen.getByRole('button', { name: 'Einstellungen schließen' }))
    const prepare = await screen.findByRole('button', { name: 'Training vorbereiten' })
    await waitFor(() => expect(prepare).toBeEnabled())
    expect(prepareTraining).not.toHaveBeenCalled()
    fireEvent.click(prepare)
    await waitFor(() => expect(prepareTraining).toHaveBeenCalledTimes(1))
  })
  it('shows the message of the backend when the address does not answer', async () => {
    window.localStorage.setItem(CONNECTION_KEY, 'wifi')
    window.localStorage.setItem(ADDRESS_KEY, '192.168.1.20')
    answer = () => ({ ok: false, body: { detail: { message: 'Trainer unter dieser Adresse nicht erreichbar.' } } })
    render(<Panel candidate={null} />)
    expect((await screen.findAllByText('Trainer unter dieser Adresse nicht erreichbar.')).length).toBeGreaterThan(0)
    expect(screen.getByRole('button', { name: 'Trainer erneut suchen' })).toBeEnabled()
  })
  it('goes back to Bluetooth', async () => {
    window.localStorage.setItem(CONNECTION_KEY, 'wifi')
    render(<Panel candidate={null} />)
    await waitFor(() => expect(scans).toHaveLength(1))
    const dialog = await settings()
    fireEvent.click(within(dialog).getByLabelText('Bluetooth'))
    await waitFor(() => expect(scans.at(-1)).toEqual({ mode: 'ble_gear' }))
    expect(storedConnection()).toBe('bluetooth')
  })
  it('matches names and addresses and explains WLAN failures', () => {
    const other = device('KICKR CORE 1234', '77777777-1111-4444-8888-111111111111')
    const mine = device('KICKR-CORE-809F')
    expect(matchingTrainers([other, mine], 'KICKR CORE 809F', 'wifi_gear')).toEqual([mine])
    expect(matchingTrainers([other], 'KICKR CORE 809F', 'wifi_gear')).toEqual([other])
    expect(matchingTrainers([mine], 'KICKR CORE 809F', 'ble_gear')).toEqual([])
    expect(['192.168.1.20', '1.2.3', '192.168.1.256', '192.168.01.2', 'kickr.local'].map(validAddress)).toEqual([true, false, false, false, false])
    expect(trainerPreparationMessage('dircon_unreachable', 'wifi_gear')).toMatch(/WLAN nicht erreichbar/)
    expect(trainerPreparationMessage('ftms_profile_missing', 'ble_gear')).toMatch(/Bluetooth/)
    expect(trainerPreparationMessage('ftms_profile_missing', 'wifi_gear')).toMatch(/WLAN/)
    expect(trainerPreparationMessage('ftms_target_power_unsupported', 'wifi_gear')).toMatch(/Sollleistung/)
  })
})
