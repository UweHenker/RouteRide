import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import GuidedTrainerTest from '../src/components/GuidedTrainerTest'
import { startPermission } from '../src/features/startPermission'
import { guideRequest, type GuideStatus } from '../src/api/testGuide'
import { readySession, runningSession } from './trainingFixture'
vi.mock('../src/api/testGuide', () => ({ guideRequest: vi.fn() }))
const empty: GuideStatus = { active: false, folder: null, archive: null, step: 0, saved_at: null, error: null, reason: null, files: [], observations: [] }
const permission = startPermission({ session: readySession, canControl: true, busy: false, exiting: false, dataStale: false, fresh: true })
function props() { return { session: readySession, permission, canControl: true, busy: false, canPrepare: false, sampleAge: 0, onPrepare: vi.fn(), onRoute: vi.fn(), onAction: vi.fn(), onGear: vi.fn() } }
describe('large guided trainer test', () => {
  it('shows why the arrow is active even before recording begins', () => {
    render(<GuidedTrainerTest {...props()} />)
    expect(screen.getByText('Grüner Pfeil: Start ist möglich.')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Testführung beginnen oder fortsetzen' })).toBeVisible()
  })
  it('restores a running guide, displays the folder and uses only an explicit start action', async () => {
    vi.mocked(guideRequest).mockResolvedValue({ ...empty, active: true, folder: 'C:\\Users\\Uwe\\Downloads\\RouteRide-Tests\\run', step: 1, saved_at: '2026-12-13T20:00:00Z' })
    const p = props()
    render(<GuidedTrainerTest {...p} />)
    fireEvent.click(screen.getByRole('button', { name: 'Testführung beginnen oder fortsetzen' }))
    await screen.findByText('Schritt 2 von 11')
    expect(p.onAction).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Jetzt Start drücken' }))
    expect(p.onAction).toHaveBeenCalledWith('start')
    expect(screen.getByText(/C:\\Users\\Uwe/)).toBeVisible()
    await waitFor(() => expect(guideRequest).toHaveBeenCalled())
  })
  it('reports a storage failure and never claims the files were saved', async () => {
    vi.mocked(guideRequest).mockResolvedValueOnce(empty).mockResolvedValueOnce({ ...empty, error: 'Downloadordner gesperrt' })
    render(<GuidedTrainerTest {...props()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Testführung beginnen oder fortsetzen' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Downloadordner gesperrt')
    expect(screen.getByText('Noch keine erfolgreiche Sicherung.')).toBeVisible()
  })
})


describe('guide follows existing emergency controls and an early explicit start', () => {
  it('lets an authenticated reading browser stop but never start a prepared ride', () => {
    const p = props()
    p.canControl = false
    p.permission = startPermission({ session: readySession, canControl: false, busy: false, exiting: false, dataStale: false, fresh: true })
    render(<GuidedTrainerTest {...p} />)
    expect(screen.getByRole('button', { name: 'Fahrt starten' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Fahrt sofort beenden' }))
    expect(p.onAction).toHaveBeenCalledWith('stop')
    expect(screen.getByRole('button', { name: 'Testführung beginnen oder fortsetzen' })).toBeDisabled()
  })
  it('does not strand the first step if the rider has already pressed Start', async () => {
    vi.mocked(guideRequest).mockResolvedValue({ ...empty, active: true, step: 0 })
    const p = props()
    p.session = runningSession
    p.permission = startPermission({ session: runningSession, canControl: true, busy: false, exiting: false, dataStale: false, fresh: true })
    render(<GuidedTrainerTest {...p} />)
    fireEvent.click(screen.getByRole('button', { name: 'Testführung beginnen oder fortsetzen' }))
    await screen.findByText('Schritt 1 von 11')
    expect(screen.getByRole('button', { name: 'Beobachtung passt – weiter' })).toBeEnabled()
  })
})
