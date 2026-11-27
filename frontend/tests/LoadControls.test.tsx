import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import LoadControls from '../src/components/LoadControls'
import { AccessContext } from '../src/features/accessContext'
import { currentSession, configureLoadMode } from '../src/api/sessions'
import { readySession } from './trainingFixture'

const mock = { ...readySession, gear: { ...readySession.gear, load_strategy: 'mock_gear' as const },
  load: { ...readySession.load, mode: 'mock_gear' as const, raw_torque_nm: 30, applied_torque_nm: 5,
    target_power_w: 40, command_gear: 12, limited_by: ['torque_limit', 'rate_limit'] } }
const response = (value: unknown) => ({ ok: true, status: 200, json: async () => value })
describe('mock load UI and contract', () => {
  it('requires explicit mode selection and displays confirmed limited outputs', () => {
    const onMode = vi.fn()
    const view = render(<LoadControls session={readySession} busy={false} stale={false} onMode={onMode} />)
    expect(onMode).not.toHaveBeenCalled()
    fireEvent.change(screen.getByLabelText('Lastmodus dieser Einheit'), { target: { value: 'mock_gear' } })
    expect(onMode).toHaveBeenCalledWith('mock_gear')
    view.rerender(<LoadControls session={mock} busy={false} stale={false} onMode={onMode} />)
    expect(screen.getByText('5 Nm')).toBeInTheDocument()
    expect(screen.getByText('30 Nm')).toBeInTheDocument()
    expect(screen.getByText(/Drehmomentgrenze, Rampe/)).toBeInTheDocument()
    expect(screen.getByText(/Messwertfolge bleibt simuliert/)).toBeInTheDocument()
  })
  it('blocks readers, active sessions and stale displays', () => {
    const p = { session: mock, busy: false, stale: false, onMode: vi.fn() }
    const view = render(<AccessContext.Provider value={{ canControl: false }}><LoadControls {...p} /></AccessContext.Provider>)
    expect(screen.getByLabelText('Lastmodus dieser Einheit')).toBeDisabled()
    view.rerender(<LoadControls {...p} session={{ ...mock, state: 'running' }} />)
    expect(screen.getByLabelText('Lastmodus dieser Einheit')).toBeDisabled()
    view.rerender(<LoadControls {...p} stale />)
    expect(screen.getAllByText('Unbekannt')).toHaveLength(3)
    expect(screen.queryByText('5 Nm')).not.toBeInTheDocument()
  })
  it('uses a protected PUT and validates the response', async () => {
    const fetchMock = vi.fn().mockResolvedValue(response(mock))
    vi.stubGlobal('fetch', fetchMock)
    expect((await configureLoadMode('id/path', 'mock_gear', new AbortController().signal)).load.mode).toBe('mock_gear')
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/sessions/id%2Fpath/load-mode', expect.objectContaining({
      method: 'PUT', body: JSON.stringify({ mode: 'mock_gear' }),
    }))
  })
  it.each([
    { ...mock.load, hardware_validated: true }, { ...mock.load, applied_torque_nm: 26 },
    { ...mock.load, target_power_w: 301 }, { ...mock.load, raw_torque_nm: -1 },
    { ...mock.load, limited_by: ['unexpected'] }, { ...mock.load, mode: 'simulation' },
  ])('rejects unsupported or unsafe load snapshots', async load => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({ ...mock, load })))
    await expect(currentSession(new AbortController().signal)).rejects.toThrow('Ungültiger Trainingszustand')
  })
})
