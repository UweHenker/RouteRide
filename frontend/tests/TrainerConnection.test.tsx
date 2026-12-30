import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import TrainingPanel, { type TrainingCandidate } from '../src/components/TrainingPanel'
import useLiveSession from '../src/features/useLiveSession'
import { currentSession, prepareSavedTraining, prepareTraining, trainingProfile, type TrainingSession } from '../src/api/sessions'
import { subscribeLive } from '../src/api/live'
import { ADDRESS_KEY, CONNECTION_KEY, matchingTrainers, storedAddress, storedConnection, validAddress, wifiReconnect } from '../src/features/trainerConnection'
import type { ResumeControl } from '../src/components/TrainingWorkspace'
import type { ResumePoint } from '../src/api/history'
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

function Panel({ candidate, resume }: { candidate: TrainingCandidate | null; resume?: ResumeControl }) {
  return <TrainingPanel candidate={candidate} feed={useLiveSession()} resume={resume} />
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
    expect((await screen.findAllByText(/im WLAN nicht gefunden\. Kurz antreten/)).length).toBeGreaterThan(0)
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
    // The rider's screenshot of 29 December: the route was loaded, but the bar still asked for one.
    expect(await screen.findByText('Strecke geladen. Als Nächstes das Training vorbereiten.')).toBeInTheDocument()
    expect(screen.queryByText('Streckendatei über das Menü auswählen.')).not.toBeInTheDocument()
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

describe('reconnecting after a WLAN loss (#256)', () => {
  const lost: TrainingSession = { ...readySession, state: 'fault', reason: 'telemetry_lost', trainer_type: 'wifi_gear',
    route_id: '11111111-2222-4333-8444-555555555555', distance_m: 1200 }
  const point: ResumePoint = { history_id: lost.id, route_id: lost.route_id!, route_name: 'Testtraining', track_index: 0,
    segment_index: 0, position_m: 1200, route_length_m: 5000, remaining_m: 3800 }

  it('only reconnects on request and then prepares the rest of the same ride', async () => {
    window.localStorage.setItem(CONNECTION_KEY, 'wifi')
    vi.mocked(currentSession).mockResolvedValue(lost)
    vi.mocked(prepareSavedTraining).mockReset().mockResolvedValue({ ...readySession, id: 'training-2', trainer_type: 'wifi_gear' })
    const onContinue = vi.fn()
    const resume = { point, busy: false, error: null, onContinue }
    const { rerender } = render(<Panel candidate={null} resume={resume} />)
    expect((await screen.findAllByText(/WLAN-Verbindung zum Trainer unterbrochen/)).length).toBeGreaterThan(0)
    expect(screen.getByText(/Nicht weitertreten/)).toBeInTheDocument()
    await waitFor(() => expect(scans).toHaveLength(1)) // the search of the start page, nothing is prepared
    expect(onContinue).not.toHaveBeenCalled()
    expect(prepareSavedTraining).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Neu verbinden und weiterfahren' }))
    expect(onContinue).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(scans).toHaveLength(2))
    expect(scans.at(-1)).toEqual({ mode: 'wifi_gear' })
    expect(screen.queryByRole('button', { name: 'Neu verbinden und weiterfahren' })).not.toBeInTheDocument()
    // The workspace loads the route of the last ride with its resume position.
    rerender(<Panel resume={resume} candidate={{ routeId: point.route_id, profile, name: 'Testtraining',
      resume: { trackIndex: 0, segmentIndex: 0, startOffsetM: 1200 } }} />)
    await waitFor(() => expect(prepareSavedTraining).toHaveBeenCalledWith(point.route_id, 0, 0, expect.any(AbortSignal), ID, 1200))
    expect(prepareSavedTraining).toHaveBeenCalledTimes(1)
  })
  it('never covers the warning with the import dialog that opens at start (ADR 0025)', async () => {
    window.localStorage.setItem(CONNECTION_KEY, 'wifi')
    // Page reloaded during the ride: no route is loaded in the page when the link breaks.
    vi.mocked(currentSession).mockResolvedValue({ ...lost, state: 'running', reason: 'running' })
    render(<Panel candidate={null} resume={{ point, busy: false, error: null, onContinue: vi.fn() }} />)
    await screen.findByText('Training läuft', { exact: true })
    act(() => { vi.mocked(subscribeLive).mock.lastCall![0](lost) })
    expect(await screen.findByText(/Nicht weitertreten/)).toBeInTheDocument()
    await act(async () => { await new Promise(resolve => setTimeout(resolve, 50)) }) // the dialog opens on a timer
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Neu verbinden und weiterfahren' })).toBeEnabled()
  })
  it('offers it only for a lost WLAN link of the ride that can be continued', () => {
    expect(wifiReconnect(lost, point)).toEqual({ lost: true, resumable: true })
    expect(wifiReconnect({ ...lost, reason: 'connection_lost' }, point).resumable).toBe(true)
    expect(wifiReconnect(lost, { ...point, history_id: 'other' })).toEqual({ lost: true, resumable: false })
    expect(wifiReconnect(lost, null)).toEqual({ lost: true, resumable: false })
    expect(wifiReconnect({ ...lost, trainer_type: 'ble_gear' }, point).lost).toBe(false)
    expect(wifiReconnect({ ...lost, reason: 'command_failed' }, point).lost).toBe(false)
    expect(wifiReconnect({ ...lost, state: 'paused' }, point).lost).toBe(false)
  })
})
